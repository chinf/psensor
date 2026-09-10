/*
 * Battery charge level provider, reading /sys/class/power_supply.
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

#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <pbattery.h>
#include <plog.h>

static const char *POWER_SUPPLY_DIR = "/sys/class/power_supply";
static const char *PROVIDER_NAME = "battery";

/* Reads the first line of a sysfs attribute into 'buf'.  Returns 1
 * on success, 0 otherwise. */
static int read_attr(const char *dir, const char *attr,
		     char *buf, size_t len)
{
	char path[512];
	FILE *f;
	size_t n;

	snprintf(path, sizeof(path), "%s/%s", dir, attr);

	f = fopen(path, "r");
	if (!f)
		return 0;

	if (!fgets(buf, len, f)) {
		fclose(f);
		return 0;
	}
	fclose(f);

	n = strlen(buf);
	while (n && (buf[n-1] == '\n' || buf[n-1] == '\r'))
		buf[--n] = '\0';

	return 1;
}

static double read_capacity(const char *dir)
{
	char buf[32];
	char *end;
	double v;

	if (!read_attr(dir, "capacity", buf, sizeof(buf)))
		return UNKNOWN_DBL_VALUE;

	v = strtod(buf, &end);
	if (end == buf)
		return UNKNOWN_DBL_VALUE;

	return v;
}

static struct psensor *create_battery_sensor(const char *dev,
					     const char *dir,
					     int measures_len)
{
	char *id, *name, *chip, *path;
	char model[128];
	struct psensor *s;
	int type;

	id = malloc(strlen(PROVIDER_NAME) + 1 + strlen(dev) + 1);
	sprintf(id, "%s %s", PROVIDER_NAME, dev);

	name = malloc(strlen(_("Battery")) + 1 + strlen(dev) + 1);
	sprintf(name, "%s %s", _("Battery"), dev);

	if (read_attr(dir, "model_name", model, sizeof(model)) && model[0])
		chip = strdup(model);
	else
		chip = strdup(_("Battery"));

	type = SENSOR_TYPE_BATTERY | SENSOR_TYPE_PERCENT;

	s = psensor_create(id, name, chip, type, measures_len);

	path = strdup(dir);
	s->provider_data = path;
	s->provider_data_free_fct = free;

	return s;
}

void battery_psensor_list_append(struct psensor ***sensors, int measures_len)
{
	DIR *d;
	struct dirent *e;
	char dir[512];
	char type[32];
	struct psensor *s;

	d = opendir(POWER_SUPPLY_DIR);
	if (!d) {
		log_debug("%s: cannot open %s", PROVIDER_NAME, POWER_SUPPLY_DIR);
		return;
	}

	while ((e = readdir(d))) {
		if (e->d_name[0] == '.')
			continue;

		snprintf(dir, sizeof(dir), "%s/%s", POWER_SUPPLY_DIR, e->d_name);

		if (!read_attr(dir, "type", type, sizeof(type)))
			continue;

		if (strcmp(type, "Battery"))
			continue;

		/* Skip peripherals (mice, keyboards...) without a
		 * numeric capacity. */
		if (read_capacity(dir) == UNKNOWN_DBL_VALUE)
			continue;

		s = create_battery_sensor(e->d_name, dir, measures_len);
		log_debug("%s: found %s", PROVIDER_NAME, s->id);
		psensor_list_append(sensors, s);
	}

	closedir(d);
}

void battery_psensor_list_update(struct psensor **sensors)
{
	struct psensor *s;
	double v;

	while (*sensors) {
		s = *sensors;

		if (!(s->type & SENSOR_TYPE_REMOTE)
		    && (s->type & SENSOR_TYPE_BATTERY)
		    && s->provider_data) {
			v = read_capacity((const char *)s->provider_data);
			if (v != UNKNOWN_DBL_VALUE)
				psensor_set_current_value(s, v);
		}

		sensors++;
	}
}
