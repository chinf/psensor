/*
 * Network traffic rate provider, reading /proc/net/dev.
 *
 * This program is free software; you can redistribute it and/or
 * modify it under the terms of the GNU General Public License as
 * published by the Free Software Foundation; either version 2 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA
 * 02110-1301 USA
 */
#include <locale.h>
#include <libintl.h>
#define _(str) gettext(str)

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>

#include <pnet.h>
#include <plog.h>

static const char *NET_DEV = "/proc/net/dev";
static const char *PROVIDER_NAME = "net";

enum net_dir { NET_IN, NET_OUT };

struct net_data {
	char *ifname;
	enum net_dir dir;
	unsigned long long last_bytes;
	struct timeval last_time;
	int has_last;
};

static void net_data_free(void *p)
{
	struct net_data *d = p;

	free(d->ifname);
	free(d);
}

/* Virtual interfaces that only add noise to the list. */
static int is_ignored_interface(const char *name)
{
	static const char *prefixes[] = {
		"lo", "veth", "docker", "br-", "virbr", "vmnet", NULL
	};
	int i;

	for (i = 0; prefixes[i]; i++)
		if (!strncmp(name, prefixes[i], strlen(prefixes[i])))
			return 1;

	return 0;
}

/* Reads the rx/tx byte counters of 'ifname'.  Returns 1 on success. */
static int read_counters(const char *ifname,
			 unsigned long long *rx,
			 unsigned long long *tx)
{
	FILE *f;
	char line[512], name[64];
	char *colon, *p;
	unsigned long long v[16];
	int n, ret;

	f = fopen(NET_DEV, "r");
	if (!f)
		return 0;

	ret = 0;
	while (fgets(line, sizeof(line), f)) {
		colon = strchr(line, ':');
		if (!colon)
			continue;

		*colon = '\0';
		p = line;
		while (*p == ' ')
			p++;
		strncpy(name, p, sizeof(name) - 1);
		name[sizeof(name) - 1] = '\0';

		if (strcmp(name, ifname))
			continue;

		n = sscanf(colon + 1,
			   "%llu %llu %llu %llu %llu %llu %llu %llu "
			   "%llu %llu %llu %llu %llu %llu %llu %llu",
			   &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6],
			   &v[7], &v[8], &v[9], &v[10], &v[11], &v[12],
			   &v[13], &v[14], &v[15]);
		if (n >= 9) {
			*rx = v[0];
			*tx = v[8];
			ret = 1;
		}
		break;
	}

	fclose(f);
	return ret;
}

static struct psensor *create_sensor(const char *ifname,
				     enum net_dir dir,
				     int measures_len)
{
	char *id, *name;
	const char *dirstr, *dirlabel;
	struct net_data *d;
	struct psensor *s;

	dirstr = dir == NET_IN ? "in" : "out";
	dirlabel = dir == NET_IN ? _("in") : _("out");

	id = malloc(strlen(PROVIDER_NAME) + strlen(ifname) + strlen(dirstr) + 3);
	sprintf(id, "%s %s %s", PROVIDER_NAME, ifname, dirstr);

	name = malloc(strlen(ifname) + strlen(dirlabel) + 2);
	sprintf(name, "%s %s", ifname, dirlabel);

	s = psensor_create(id,
			   name,
			   strdup(_("Network")),
			   SENSOR_TYPE_NETRATE,
			   measures_len);

	d = malloc(sizeof(struct net_data));
	d->ifname = strdup(ifname);
	d->dir = dir;
	d->has_last = 0;
	d->last_bytes = 0;

	s->provider_data = d;
	s->provider_data_free_fct = net_data_free;

	return s;
}

void net_psensor_list_append(struct psensor ***sensors, int measures_len)
{
	FILE *f;
	char line[512], name[64];
	char *colon, *p;

	f = fopen(NET_DEV, "r");
	if (!f) {
		log_debug("%s: cannot open %s", PROVIDER_NAME, NET_DEV);
		return;
	}

	while (fgets(line, sizeof(line), f)) {
		colon = strchr(line, ':');
		if (!colon)
			continue;

		*colon = '\0';
		p = line;
		while (*p == ' ')
			p++;
		strncpy(name, p, sizeof(name) - 1);
		name[sizeof(name) - 1] = '\0';

		if (!name[0] || is_ignored_interface(name))
			continue;

		log_debug("%s: found interface %s", PROVIDER_NAME, name);
		psensor_list_append(sensors,
				    create_sensor(name, NET_IN, measures_len));
		psensor_list_append(sensors,
				    create_sensor(name, NET_OUT, measures_len));
	}

	fclose(f);
}

static void update_sensor(struct psensor *s)
{
	struct net_data *d;
	unsigned long long rx, tx, bytes;
	struct timeval now;
	double dt, rate;

	d = s->provider_data;

	if (!read_counters(d->ifname, &rx, &tx))
		return;

	bytes = d->dir == NET_IN ? rx : tx;
	gettimeofday(&now, NULL);

	if (d->has_last && bytes >= d->last_bytes) {
		dt = (now.tv_sec - d->last_time.tv_sec)
			+ (now.tv_usec - d->last_time.tv_usec) / 1e6;
		if (dt > 0) {
			/* kB/s (1000 bytes) */
			rate = (double)(bytes - d->last_bytes) / dt / 1000.0;
			psensor_set_current_value(s, rate);
		}
	}

	d->last_bytes = bytes;
	d->last_time = now;
	d->has_last = 1;
}

void net_psensor_list_update(struct psensor **sensors)
{
	struct psensor *s;

	while (*sensors) {
		s = *sensors;

		if (!(s->type & SENSOR_TYPE_REMOTE)
		    && (s->type & SENSOR_TYPE_NETRATE)
		    && s->provider_data)
			update_sensor(s);

		sensors++;
	}
}
