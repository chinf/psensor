#!/usr/bin/env python3
"""
Patch chinf/psensor src/graph.c to draw a dual-y-axis graph:
- left axis: temperature, rounded to visible multiples of 5
- right axis: percentage sensors, fixed 0..100%, labeled every 5%
- gridlines/tick labels at every 5-unit tick
- minor vertical gridlines and a graph border

Run from the root of a chinf/psensor checkout:
    python3 psensor_dual_axis_patcher.py
Then build psensor normally.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path.cwd()
GRAPH_C = ROOT / "src" / "graph.c"


def die(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def replace_once(text: str, pattern: str, replacement: str, label: str) -> str:
    new_text, count = re.subn(pattern, replacement, text, count=1, flags=re.S | re.M)
    if count != 1:
        die(f"could not patch {label}; expected exactly one match, got {count}")
    return new_text


def main() -> None:
    if not GRAPH_C.exists():
        die("src/graph.c not found; run this script from the psensor repository root")

    text = GRAPH_C.read_text(encoding="utf-8")

    # snprintf() is used by the new axis-label formatter.
    if "#include <stdio.h>" not in text:
        text = text.replace("#include <stdlib.h>\n", "#include <stdlib.h>\n#include <stdio.h>\n", 1)

    if "compute_temp_axis" in text and "draw_axis_labels" in text:
        print("src/graph.c already appears to be patched; no changes made")
        return

    # 1) Store a real right-side margin in graph_info.
    text = replace_once(
        text,
        r"(\t/\* Width of the drawing canvas \*/\n\tint width;\n)",
        r"\1\n\t/* Width reserved for the right-side percentage axis labels */\n\tint g_rxoff;\n",
        "graph_info right-axis field",
    )

    # 2) Make compute_y robust and add axis/tick helpers.
    text = replace_once(
        text,
        r"static double compute_y\(double value, double min, double max, int height, int off\)\n\{.*?\n\}\n\n(?=static char \*time_to_str)",
        r'''static double compute_y(double value, double min, double max, int height, int off)
{
	double t;

	if (max <= min)
		return off + ((double)height / 2.0);

	t = value - min;
	return height - ((double)height * (t / (max - min))) + off;
}

static double round_down_to_multiple(double value, double step)
{
	return floor(value / step) * step;
}

static double round_up_to_multiple(double value, double step)
{
	return ceil(value / step) * step;
}

static double celsius_to_display_temp(double celsius, int use_celsius)
{
	return use_celsius ? celsius : (celsius * 9.0 / 5.0) + 32.0;
}

static double display_temp_to_celsius(double temp, int use_celsius)
{
	return use_celsius ? temp : (temp - 32.0) * 5.0 / 9.0;
}

static void compute_temp_axis(double min_celsius,
			      double max_celsius,
			      int use_celsius,
			      double *axis_min_celsius,
			      double *axis_max_celsius)
{
	double min_display, max_display;

	if (!isfinite(min_celsius) || !isfinite(max_celsius) ||
	    min_celsius == UNKNOWN_DBL_VALUE ||
	    max_celsius == UNKNOWN_DBL_VALUE ||
	    max_celsius < min_celsius) {
		min_celsius = 0.0;
		max_celsius = 100.0;
	}

	min_display = celsius_to_display_temp(min_celsius, use_celsius);
	max_display = celsius_to_display_temp(max_celsius, use_celsius);

	min_display = round_down_to_multiple(min_display, 5.0);
	max_display = round_up_to_multiple(max_display, 5.0);

	if (max_display <= min_display)
		max_display = min_display + 5.0;

	*axis_min_celsius = display_temp_to_celsius(min_display, use_celsius);
	*axis_max_celsius = display_temp_to_celsius(max_display, use_celsius);
}

static void format_temp_axis_label(char *buf,
				   size_t buf_size,
				   double display_value,
				   int use_celsius)
{
	snprintf(buf,
		 buf_size,
		 "%d%s",
		 (int)lrint(display_value),
		 use_celsius ? "C" : "F");
}

static void format_percent_axis_label(char *buf, size_t buf_size, double value)
{
	snprintf(buf, buf_size, "%d%%", (int)lrint(value));
}

static void show_text_vcenter(cairo_t *cr, double x, double y, const char *text)
{
	cairo_text_extents_t te;

	cairo_text_extents(cr, text, &te);
	cairo_move_to(cr, x, y - te.y_bearing - (te.height / 2.0));
	cairo_show_text(cr, text);
}

static double get_max_temp_axis_label_width(cairo_t *cr,
					   double axis_min_celsius,
					   double axis_max_celsius,
					   int use_celsius)
{
	double display_min, display_max, v, max_width;
	char label[32];
	cairo_text_extents_t te;

	display_min = celsius_to_display_temp(axis_min_celsius, use_celsius);
	display_max = celsius_to_display_temp(axis_max_celsius, use_celsius);
	max_width = 0.0;

	for (v = display_min; v <= display_max + 0.001; v += 5.0) {
		format_temp_axis_label(label, sizeof(label), v, use_celsius);
		cairo_text_extents(cr, label, &te);
		if (te.width > max_width)
			max_width = te.width;
	}

	return max_width;
}

static double get_max_percent_axis_label_width(cairo_t *cr)
{
	double v, max_width;
	char label[32];
	cairo_text_extents_t te;

	max_width = 0.0;
	for (v = 0.0; v <= 100.0 + 0.001; v += 5.0) {
		format_percent_axis_label(label, sizeof(label), v);
		cairo_text_extents(cr, label, &te);
		if (te.width > max_width)
			max_width = te.width;
	}

	return max_width;
}

static void draw_axis_labels(cairo_t *cr,
			     double temp_min,
			     double temp_max,
			     int use_celsius,
			     struct graph_info *info)
{
	double temp_display_min, temp_display_max, v, y;
	char label[32];
	cairo_text_extents_t te;

	cairo_set_source_rgb(cr,
			     theme_fg_color.red,
			     theme_fg_color.green,
			     theme_fg_color.blue);

	temp_display_min = celsius_to_display_temp(temp_min, use_celsius);
	temp_display_max = celsius_to_display_temp(temp_max, use_celsius);

	for (v = temp_display_min; v <= temp_display_max + 0.001; v += 5.0) {
		double tick_celsius = display_temp_to_celsius(v, use_celsius);

		y = compute_y(tick_celsius, temp_min, temp_max,
			      info->g_height, info->g_yoff);
		format_temp_axis_label(label, sizeof(label), v, use_celsius);
		cairo_text_extents(cr, label, &te);
		show_text_vcenter(cr,
				  info->g_xoff - GRAPH_H_PADDING - te.width,
				  y,
				  label);

		/* left-axis tick */
		cairo_move_to(cr, info->g_xoff - 3, y);
		cairo_line_to(cr, info->g_xoff, y);
	}

	for (v = 0.0; v <= 100.0 + 0.001; v += 5.0) {
		y = compute_y(v, 0.0, 100.0, info->g_height, info->g_yoff);
		format_percent_axis_label(label, sizeof(label), v);
		show_text_vcenter(cr,
				  info->g_xoff + info->g_width + GRAPH_H_PADDING,
				  y,
				  label);

		/* right-axis tick */
		cairo_move_to(cr, info->g_xoff + info->g_width, y);
		cairo_line_to(cr, info->g_xoff + info->g_width + 3, y);
	}

	cairo_stroke(cr);
}

''',
        "compute_y and axis helpers",
    )

    # 3) Right-side blanking region should use g_rxoff instead of overpainting an arbitrary width.
    text = replace_once(
        text,
        r"static void draw_right_region\(cairo_t \*cr, struct graph_info \*info\)\n\{.*?\n\}\n\n(?=static void\n?draw_graph_background)",
        r'''static void draw_right_region(cairo_t *cr, struct graph_info *info)
{
	cairo_set_source_rgb(cr,
			     theme_bg_color.red,
			     theme_bg_color.green,
			     theme_bg_color.blue);
	cairo_rectangle(cr,
			info->g_xoff + info->g_width,
			0,
			info->g_rxoff,
			info->height);
	cairo_fill(cr);
}

''',
        "draw_right_region",
    )

    # 4) Replace the single-axis 10-degree background grid with dual-axis 5-unit gridlines.
    text = replace_once(
        text,
        r"static void draw_background_lines\(cairo_t \*cr,\n\t\t\t\t      int min, int max,\n\t\t\t\t      struct config \*config,\n\t\t\t\t      struct graph_info \*info\)\n\{.*?\n\}\n\n(?=/\* Keys: sensor identifier\.)",
        r'''static void draw_background_lines(cairo_t *cr,
				      double temp_min,
				      double temp_max,
				      int use_celsius,
				      struct config *config,
				      struct graph_info *info)
{
	int i;
	double x, y, v, display_min, display_max;
	struct color *color;

	color = config->graph_fgcolor;

	cairo_set_line_width(cr, 1);
	cairo_set_dash(cr, dashes, ndash, 0);
	cairo_set_source_rgb(cr, color->red, color->green, color->blue);

	/* Vertical minor grid: ten time divisions instead of only five. */
	for (i = 0; i <= 10; i++) {
		x = i * ((double)info->g_width / 10.0) + info->g_xoff;
		cairo_move_to(cr, x, info->g_yoff);
		cairo_line_to(cr, x, info->g_yoff + info->g_height);
	}

	/* Temperature gridlines: every 5 units on the visible temperature axis. */
	display_min = celsius_to_display_temp(temp_min, use_celsius);
	display_max = celsius_to_display_temp(temp_max, use_celsius);
	for (v = display_min; v <= display_max + 0.001; v += 5.0) {
		y = compute_y(display_temp_to_celsius(v, use_celsius),
			      temp_min,
			      temp_max,
			      info->g_height,
			      info->g_yoff);
		cairo_move_to(cr, info->g_xoff, y);
		cairo_line_to(cr, info->g_xoff + info->g_width, y);
	}

	/* Percentage gridlines: every 5% on the fixed right-hand 0..100 axis. */
	for (v = 0.0; v <= 100.0 + 0.001; v += 5.0) {
		y = compute_y(v, 0.0, 100.0, info->g_height, info->g_yoff);
		cairo_move_to(cr, info->g_xoff, y);
		cairo_line_to(cr, info->g_xoff + info->g_width, y);
	}

	cairo_stroke(cr);

	/* Draw a solid border around the plot area after the dashed grid. */
	cairo_set_dash(cr, NULL, 0, 0);
	cairo_rectangle(cr,
			info->g_xoff,
			info->g_yoff,
			info->g_width,
			info->g_height);
	cairo_stroke(cr);
}

''',
        "draw_background_lines",
    )

    # 5) Replace graph_update so dimensions, axes, labels, and percent curves are coherent.
    text = replace_once(
        text,
        r"void\ngraph_update\(struct psensor \*\*sensors,\n\t     GtkWidget \*w_graph,\n\t     struct config \*config,\n\t     GtkWidget \*window\)\n\{.*?\n\}\n\n(?=int\ncompute_values_max_length)",
        r'''void
graph_update(struct psensor **sensors,
	     GtkWidget *w_graph,
	     struct config *config,
	     GtkWidget *window)
{
	int et, bt, width, height, g_width, g_height;
	double min_rpm, max_rpm, mint, maxt, min, max;
	double temp_axis_min, temp_axis_max;
	/* horizontal and vertical offset of the graph */
	int g_xoff, g_yoff, g_rxoff, no_graphs, use_celsius;
	cairo_surface_t *cst;
	cairo_t *cr, *cr_pixmap;
	char *str_btime, *str_etime;
	cairo_text_extents_t te_btime, te_etime;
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

	if (config_get_temperature_unit() == CELSIUS)
		use_celsius = 1;
	else
		use_celsius = 0;

	mint = get_min_temp(enabled_sensors);
	maxt = get_max_temp(enabled_sensors);
	compute_temp_axis(mint, maxt, use_celsius,
			  &temp_axis_min, &temp_axis_max);

	et = get_graph_end_time_s(enabled_sensors);
	bt = get_graph_begin_time_s(config, et);
	str_btime = time_to_str(bt);
	str_etime = time_to_str(et);
	if (!str_btime)
		str_btime = strdup("");
	if (!str_etime)
		str_etime = strdup("");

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

	cairo_text_extents(cr, str_etime, &te_etime);
	cairo_text_extents(cr, str_btime, &te_btime);

	g_yoff = GRAPH_V_PADDING;
	info.g_yoff = g_yoff;
	g_height = height - GRAPH_V_PADDING;
	if (te_etime.height > te_btime.height)
		g_height -= GRAPH_V_PADDING + te_etime.height + GRAPH_V_PADDING;
	else
		g_height -= GRAPH_V_PADDING + te_btime.height + GRAPH_V_PADDING;
	if (g_height < 1)
		g_height = 1;
	info.g_height = g_height;

	g_xoff = (2 * GRAPH_H_PADDING) +
		 (int)ceil(get_max_temp_axis_label_width(cr,
						       temp_axis_min,
						       temp_axis_max,
						       use_celsius));
	g_rxoff = (2 * GRAPH_H_PADDING) +
		  (int)ceil(get_max_percent_axis_label_width(cr));
	info.g_xoff = g_xoff;
	info.g_rxoff = g_rxoff;

	g_width = width - g_xoff - g_rxoff;
	if (g_width < 1)
		g_width = 1;
	info.g_width = g_width;

	draw_graph_background(cr, config, &info);

	/* Set the color for text drawing */
	cairo_set_source_rgb(cr,
			     theme_fg_color.red,
			     theme_fg_color.green,
			     theme_fg_color.blue);

	/* draw graph begin time */
	cairo_move_to(cr, g_xoff, height - GRAPH_V_PADDING);
	cairo_show_text(cr, str_btime);
	free(str_btime);

	/* draw graph end time */
	cairo_move_to(cr,
		      g_xoff + g_width - te_etime.width,
		      height - GRAPH_V_PADDING);
	cairo_show_text(cr, str_etime);
	free(str_etime);

	draw_background_lines(cr,
			      temp_axis_min,
			      temp_axis_max,
			      use_celsius,
			      config,
			      &info);

	/* Draw curves. Temperatures use the left axis; percentages use the
	 * fixed right 0..100% axis. RPM sensors keep their historical auto-scale,
	 * because they are neither temperature nor percentage values.
	 */
	if (bt && et) {
		sensor_cur = enabled_sensors;
		cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
		cairo_set_line_width(cr, 1);
		no_graphs = 1;
		while (*sensor_cur) {
			struct psensor *s = *sensor_cur;
			no_graphs = 0;

			if (s->type & SENSOR_TYPE_PERCENT) {
				min = 0.0;
				max = 100.0;
			} else if (s->type & SENSOR_TYPE_RPM) {
				min = min_rpm;
				max = max_rpm;
				if (max <= min) {
					min -= 1.0;
					max += 1.0;
				}
			} else {
				min = temp_axis_min;
				max = temp_axis_max;
			}

			if (is_smooth_curves_enabled)
				draw_sensor_smooth_curve(s, cr,
							 min, max,
							 bt, et,
							 &info);
			else
				draw_sensor_curve(s, cr,
						  min, max,
						  bt, et,
						  &info);
			sensor_cur++;
		}
		if (no_graphs)
			display_no_graphs_warning(cr,
						  g_xoff + 12,
						  g_height / 2);
	}

	draw_left_region(cr, &info);
	draw_right_region(cr, &info);

	draw_axis_labels(cr,
			 temp_axis_min,
			 temp_axis_max,
			 use_celsius,
			 &info);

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

''',
        "graph_update",
    )

    backup = GRAPH_C.with_suffix(".c.bak")
    backup.write_text(GRAPH_C.read_text(encoding="utf-8"), encoding="utf-8")
    GRAPH_C.write_text(text, encoding="utf-8")

    print(f"patched {GRAPH_C}")
    print(f"backup saved to {backup}")


if __name__ == "__main__":
    main()
