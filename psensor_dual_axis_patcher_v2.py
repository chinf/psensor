#!/usr/bin/env python3
"""
Patch chinf/psensor src/graph.c to draw temperature sensors on the left
Y axis and percent sensors on a right 0-100% Y axis.

Run from the root of the psensor checkout:

    python3 psensor_dual_axis_patcher_v2.py

The script writes src/graph.c.bak before changing src/graph.c.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

GRAPH = Path("src/graph.c")


def find_function_span(text: str, name: str) -> tuple[int, int]:
    """Return [start, end) span of a C function definition by brace matching."""
    # Match the beginning of a likely function definition.  This intentionally
    # allows newlines in the return type/signature because upstream formatting
    # has changed across psensor versions.
    pat = re.compile(
        r"(?m)^[ \t]*(?:static[ \t]+)?[A-Za-z_][A-Za-z0-9_ \t\n\r\*]*\b"
        + re.escape(name)
        + r"[ \t\n\r]*\([^;]*?\)[ \t\n\r]*\{"
    )
    m = pat.search(text)
    if not m:
        raise RuntimeError(f"could not find function definition for {name}()")

    start = m.start()
    brace = text.find("{", m.start(), m.end())
    if brace < 0:
        raise RuntimeError(f"internal error: no opening brace for {name}()")

    i = brace
    depth = 0
    in_line_comment = False
    in_block_comment = False
    in_string = False
    in_char = False
    escape = False

    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        elif in_char:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == "'":
                in_char = False
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch == '"':
                in_string = True
            elif ch == "'":
                in_char = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return start, i + 1
        i += 1

    raise RuntimeError(f"could not find end of {name}()")


def replace_function(text: str, name: str, replacement: str) -> str:
    start, end = find_function_span(text, name)
    return text[:start] + replacement.strip() + "\n" + text[end:]


COMPUTE_Y_AND_HELPERS = r'''
static double compute_y(double value, double min, double max, int height, int off)
{
	if (max <= min)
		return off + ((double)height / 2.0);

	if (value < min)
		value = min;
	else if (value > max)
		value = max;

	return height - ((double)height * ((value - min) / (max - min))) + off;
}

static double round_down_to_5(double value)
{
	return floor(value / 5.0) * 5.0;
}

static double round_up_to_5(double value)
{
	return ceil(value / 5.0) * 5.0;
}

static void make_axis_range(double raw_min, double raw_max,
				    double *axis_min, double *axis_max)
{
	if (raw_min == UNKNOWN_DBL_VALUE || raw_max == UNKNOWN_DBL_VALUE) {
		*axis_min = 0.0;
		*axis_max = 100.0;
		return;
	}

	*axis_min = round_down_to_5(raw_min);
	*axis_max = round_up_to_5(raw_max);

	if (*axis_max <= *axis_min)
		*axis_max = *axis_min + 5.0;
}

static int has_sensor_type(struct psensor **sensors, int type)
{
	while (sensors && *sensors) {
		if ((*sensors)->type & type)
			return 1;
		sensors++;
	}
	return 0;
}

static int has_temperature_sensor(struct psensor **sensors)
{
	while (sensors && *sensors) {
		if (!((*sensors)->type & SENSOR_TYPE_RPM)
		    && !((*sensors)->type & SENSOR_TYPE_PERCENT))
			return 1;
		sensors++;
	}
	return 0;
}

static void draw_graph_border(cairo_t *cr, struct config *config,
			      struct graph_info *info)
{
	struct color *color;

	color = config->graph_fgcolor;
	cairo_set_dash(cr, NULL, 0, 0);
	cairo_set_line_width(cr, 1);
	cairo_set_source_rgb(cr, color->red, color->green, color->blue);
	cairo_rectangle(cr,
		      info->g_xoff + 0.5,
		      info->g_yoff + 0.5,
		      info->g_width - 1,
		      info->g_height - 1);
	cairo_stroke(cr);
}

static void draw_axis_labels(cairo_t *cr, double axis_min, double axis_max,
			     int use_celsius, int draw_percent_axis,
			     struct graph_info *info)
{
	double v, y;
	char label[32];
	char *tlabel;
	cairo_text_extents_t te;

	cairo_set_dash(cr, NULL, 0, 0);
	cairo_set_source_rgb(cr,
			     theme_fg_color.red,
			     theme_fg_color.green,
			     theme_fg_color.blue);

	for (v = axis_min; v <= axis_max + 0.01; v += 5.0) {
		y = compute_y(v, axis_min, axis_max, info->g_height, info->g_yoff);

		tlabel = psensor_value_to_str(SENSOR_TYPE_TEMP, v, use_celsius);
		cairo_text_extents(cr, tlabel, &te);
		cairo_move_to(cr,
			      GRAPH_H_PADDING,
			      y + (te.height / 2.0));
		cairo_show_text(cr, tlabel);
		free(tlabel);
	}

	if (draw_percent_axis) {
		for (v = 0.0; v <= 100.01; v += 5.0) {
			y = compute_y(v, 0.0, 100.0,
				      info->g_height, info->g_yoff);
			snprintf(label, sizeof(label), "%.0f%%", v);
			cairo_text_extents(cr, label, &te);
			cairo_move_to(cr,
				      info->g_xoff + info->g_width
				      + GRAPH_H_PADDING,
				      y + (te.height / 2.0));
			cairo_show_text(cr, label);
		}
	}
}
'''


DRAW_RIGHT_REGION = r'''
static void draw_right_region(cairo_t *cr, struct graph_info *info)
{
	cairo_set_source_rgb(cr,
			     theme_bg_color.red,
			     theme_bg_color.green,
			     theme_bg_color.blue);
	cairo_rectangle(cr,
			info->g_xoff + info->g_width,
			0,
			info->width - (info->g_xoff + info->g_width),
			info->height);
	cairo_fill(cr);
}
'''


DRAW_BACKGROUND_LINES = r'''
static void draw_background_lines(cairo_t *cr, double axis_min, double axis_max,
				  struct config *config, struct graph_info *info)
{
	int i;
	double x, y, v;
	struct color *color;

	color = config->graph_fgcolor;

	/* Minor vertical grid: 10 time divisions. */
	cairo_set_line_width(cr, 0.5);
	cairo_set_dash(cr, dashes, ndash, 0);
	cairo_set_source_rgba(cr, color->red, color->green, color->blue, 0.35);
	for (i = 0; i <= 10; i++) {
		x = i * ((double)info->g_width / 10.0) + info->g_xoff;
		cairo_move_to(cr, x, info->g_yoff);
		cairo_line_to(cr, x, info->g_yoff + info->g_height);
	}
	cairo_stroke(cr);

	/* Major vertical grid: original 5 time divisions. */
	cairo_set_line_width(cr, 1);
	cairo_set_source_rgba(cr, color->red, color->green, color->blue, 0.55);
	for (i = 0; i <= 5; i++) {
		x = i * ((double)info->g_width / 5.0) + info->g_xoff;
		cairo_move_to(cr, x, info->g_yoff);
		cairo_line_to(cr, x, info->g_yoff + info->g_height);
	}
	cairo_stroke(cr);

	/* Horizontal grid: one line per 5 temperature units on left axis. */
	for (v = axis_min; v <= axis_max + 0.01; v += 5.0) {
		y = compute_y(v, axis_min, axis_max,
			      info->g_height, info->g_yoff);
		cairo_move_to(cr, info->g_xoff, y);
		cairo_line_to(cr, info->g_xoff + info->g_width, y);
	}
	cairo_stroke(cr);

	cairo_set_dash(cr, NULL, 0, 0);
}
'''


GRAPH_UPDATE = r'''
void graph_update(struct psensor **sensors,
		  GtkWidget *w_graph,
		  struct config *config,
		  GtkWidget *window)
{
	int et, bt, width, height, g_width, g_height;
	double min_rpm, max_rpm, mint, maxt, min, max;
	double temp_axis_min, temp_axis_max;
	char *str_btime, *str_etime;
	char *str_pct_max;
	/* horizontal and vertical offset of the graph */
	int g_xoff, g_yoff, no_graphs, use_celsius;
	int show_temp_axis, show_percent_axis;
	cairo_surface_t *cst;
	cairo_t *cr, *cr_pixmap;
	cairo_text_extents_t te_btime, te_etime, te_temp_max, te_temp_min;
	cairo_text_extents_t te_pct_max;
	struct psensor **sensor_cur, **enabled_sensors;
	GtkAllocation galloc;
	struct graph_info info;

	if (!gtk_widget_is_drawable(w_graph))
		return;

	if (!style)
		update_theme(window);

	enabled_sensors = list_filter_graph_enabled(sensors);
	min_rpm = get_min_rpm(enabled_sensors);
	max_rpm = get_max_rpm(enabled_sensors);
	show_temp_axis = has_temperature_sensor(enabled_sensors);
	show_percent_axis = has_sensor_type(enabled_sensors, SENSOR_TYPE_PERCENT);

	if (config_get_temperature_unit() == CELSIUS)
		use_celsius = 1;
	else
		use_celsius = 0;

	mint = get_min_temp(enabled_sensors);
	maxt = get_max_temp(enabled_sensors);
	make_axis_range(mint, maxt, &temp_axis_min, &temp_axis_max);
	if (!show_temp_axis) {
		temp_axis_min = 0.0;
		temp_axis_max = 100.0;
	}

	et = get_graph_end_time_s(enabled_sensors);
	bt = get_graph_begin_time_s(config, et);
	str_btime = time_to_str(bt);
	str_etime = time_to_str(et);
	str_pct_max = strdup("100%");

	gtk_widget_get_allocation(w_graph, &galloc);
	width = galloc.width;
	info.width = galloc.width;
	height = galloc.height;
	info.height = height;

	cst = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height);
	cr = cairo_create(cst);

	cairo_select_font_face(cr,
			       "sans-serif",
			       CAIRO_FONT_SLANT_NORMAL,
			       CAIRO_FONT_WEIGHT_NORMAL);
	cairo_set_font_size(cr, 10.0);

	cairo_text_extents(cr, str_etime ? str_etime : "", &te_etime);
	cairo_text_extents(cr, str_btime ? str_btime : "", &te_btime);
	cairo_text_extents(cr, str_pct_max, &te_pct_max);

	/* Measure left temperature-axis label width using top/bottom labels. */
	{
		char *smax;
		char *smin;

		smax = psensor_value_to_str(SENSOR_TYPE_TEMP,
					       temp_axis_max, use_celsius);
		smin = psensor_value_to_str(SENSOR_TYPE_TEMP,
					       temp_axis_min, use_celsius);
		cairo_text_extents(cr, smax, &te_temp_max);
		cairo_text_extents(cr, smin, &te_temp_min);
		free(smax);
		free(smin);
	}

	g_yoff = GRAPH_V_PADDING;
	info.g_yoff = g_yoff;
	g_height = height - GRAPH_V_PADDING;
	if (te_etime.height > te_btime.height)
		g_height -= GRAPH_V_PADDING + te_etime.height + GRAPH_V_PADDING;
	else
		g_height -= GRAPH_V_PADDING + te_btime.height + GRAPH_V_PADDING;
	info.g_height = g_height;

	if (te_temp_min.width > te_temp_max.width)
		g_xoff = (2 * GRAPH_H_PADDING) + te_temp_min.width;
	else
		g_xoff = (2 * GRAPH_H_PADDING) + te_temp_max.width;
	info.g_xoff = g_xoff;

	g_width = width - g_xoff - GRAPH_H_PADDING;
	if (show_percent_axis)
		g_width -= te_pct_max.width + (2 * GRAPH_H_PADDING);
	info.g_width = g_width;

	draw_graph_background(cr, config, &info);

	/* Set the color for text drawing. */
	cairo_set_source_rgb(cr,
			     theme_fg_color.red,
			     theme_fg_color.green,
			     theme_fg_color.blue);

	/* Draw graph begin time. */
	cairo_move_to(cr, g_xoff, height - GRAPH_V_PADDING);
	if (str_btime)
		cairo_show_text(cr, str_btime);
	free(str_btime);

	/* Draw graph end time. */
	cairo_move_to(cr,
		      width - te_etime.width - GRAPH_H_PADDING,
		      height - GRAPH_V_PADDING);
	if (str_etime)
		cairo_show_text(cr, str_etime);
	free(str_etime);

	draw_background_lines(cr, temp_axis_min, temp_axis_max, config, &info);
	draw_graph_border(cr, config, &info);

	/* Draw graphs. */
	if (bt && et) {
		sensor_cur = enabled_sensors;
		cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
		cairo_set_line_width(cr, 1);
		no_graphs = 1;
		while (*sensor_cur) {
			struct psensor *s = *sensor_cur;
			no_graphs = 0;

			if (s->type & SENSOR_TYPE_RPM) {
				min = min_rpm;
				max = max_rpm;
			} else if (s->type & SENSOR_TYPE_PERCENT) {
				min = 0.0;
				max = 100.0;
			} else {
				min = temp_axis_min;
				max = temp_axis_max;
			}

			if (is_smooth_curves_enabled)
				draw_sensor_smooth_curve(s, cr, min, max, bt, et, &info);
			else
				draw_sensor_curve(s, cr, min, max, bt, et, &info);

			sensor_cur++;
		}

		if (no_graphs)
			display_no_graphs_warning(cr, g_xoff + 12, g_height / 2);
	}

	draw_left_region(cr, &info);
	draw_right_region(cr, &info);
	draw_axis_labels(cr, temp_axis_min, temp_axis_max,
			 use_celsius, show_percent_axis, &info);

	free(str_pct_max);

	cr_pixmap = gdk_cairo_create(gtk_widget_get_window(w_graph));
	if (cr_pixmap) {
		if (config->alpha_channel_enabled)
			cairo_set_operator(cr_pixmap, CAIRO_OPERATOR_SOURCE);

		cairo_set_source_surface(cr_pixmap, cst, 0, 0);
		cairo_paint(cr_pixmap);
		cairo_destroy(cr_pixmap);
	}

	free(enabled_sensors);
	cairo_surface_destroy(cst);
	cairo_destroy(cr);
}
'''


def main() -> int:
    if not GRAPH.exists():
        print("error: run this from the root of the psensor checkout; src/graph.c was not found", file=sys.stderr)
        return 2

    text = GRAPH.read_text()
    original = text

    try:
        text = replace_function(text, "compute_y", COMPUTE_Y_AND_HELPERS)
        text = replace_function(text, "draw_right_region", DRAW_RIGHT_REGION)
        text = replace_function(text, "draw_background_lines", DRAW_BACKGROUND_LINES)
        text = replace_function(text, "graph_update", GRAPH_UPDATE)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if text == original:
        print("error: no changes produced", file=sys.stderr)
        return 1

    backup = GRAPH.with_suffix(GRAPH.suffix + ".bak")
    if not backup.exists():
        backup.write_text(original)

    GRAPH.write_text(text)
    print("patched src/graph.c")
    print("backup written to src/graph.c.bak")
    print("review with: git diff -- src/graph.c")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
