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
#ifndef _PSENSOR_PNET_H_
#define _PSENSOR_PNET_H_

#include <bool.h>
#include <psensor.h>

static inline bool net_is_supported(void) { return true; }

/* Appends two SENSOR_TYPE_NETRATE sensors (in, out) per physical
 * network interface listed in /proc/net/dev.  Values are in kB/s. */
void net_psensor_list_append(struct psensor ***, int);

void net_psensor_list_update(struct psensor **);

#endif
