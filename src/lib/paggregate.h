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
#ifndef _PSENSOR_PAGGREGATE_H_
#define _PSENSOR_PAGGREGATE_H_

#include <bool.h>
#include <psensor.h>

/* Appends the "hottest sensor" and/or "average temperature" derived
 * sensors.  They are of type SENSOR_TYPE_AGGREGATE|SENSOR_TYPE_TEMP. */
void aggregate_psensor_list_append(struct psensor ***, int measures_len,
				   bool max_enabled, bool avg_enabled);

/* Must be called after all the real providers have updated their
 * sensors. */
void aggregate_psensor_list_update(struct psensor **);

#endif
