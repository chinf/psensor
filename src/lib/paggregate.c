/*
 * Aggregate temperature sensors: hottest sensor (max of all
 * temperature sensors) and average of all temperature sensors.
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

#include <stdlib.h>
#include <string.h>

#include <paggregate.h>

#define ID_MAX "aggregate max temp"
#define ID_AVG "aggregate avg temp"

static struct psensor *create(const char *id, const char *name,
			      int measures_len)
{
	return psensor_create(strdup(id),
			      strdup(name),
			      strdup(_("Aggregate")),
			      SENSOR_TYPE_AGGREGATE | SENSOR_TYPE_TEMP,
			      measures_len);
}

void aggregate_psensor_list_append(struct psensor ***sensors,
				   int measures_len,
				   bool max_enabled, bool avg_enabled)
{
	if (max_enabled)
		psensor_list_append(sensors,
				    create(ID_MAX,
					   _("Hottest sensor"),
					   measures_len));

	if (avg_enabled)
		psensor_list_append(sensors,
				    create(ID_AVG,
					   _("Average temperature"),
					   measures_len));
}

void aggregate_psensor_list_update(struct psensor **sensors)
{
	struct psensor **cur, *s;
	double v, max, sum;
	int n;

	max = UNKNOWN_DBL_VALUE;
	sum = 0;
	n = 0;

	for (cur = sensors; *cur; cur++) {
		s = *cur;

		if (!is_temp_type(s->type) || (s->type & SENSOR_TYPE_AGGREGATE))
			continue;

		v = psensor_get_current_value(s);
		if (v == UNKNOWN_DBL_VALUE)
			continue;

		if (max == UNKNOWN_DBL_VALUE || v > max)
			max = v;

		sum += v;
		n++;
	}

	if (!n)
		return;

	for (cur = sensors; *cur; cur++) {
		s = *cur;

		if (!(s->type & SENSOR_TYPE_AGGREGATE))
			continue;

		if (!strcmp(s->id, ID_MAX))
			psensor_set_current_value(s, max);
		else if (!strcmp(s->id, ID_AVG))
			psensor_set_current_value(s, sum / n);
	}
}
