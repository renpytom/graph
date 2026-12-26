# Graph

A graphing library for Ren'Py, inspired by `matplotlib.pyplot`. It draws line graphs, scatter plots, bar graphs, pie
charts, and radar plots as displayables, which can be added to screens or shown like any other.

```renpy
define sales = graph.Graph(title="Sales", ylabel="Units").plot([3, 5, 4, 8], label="Apples").legend()

screen sales():
    add sales xysize (600, 400)
```

## Installing

Copy this directory to `game/libs/graph` in your game. The library is the single file `graph_ren.py`, which defines
everything in the `graph` store, so the names below are written `graph.Graph`, `graph.Theme`, and so on.

The library requires a version of Ren'Py that has the `Canvas` displayable.

## Making a graph

A graph is made by creating a `graph.Graph` and calling its methods. Each method that adds to or changes the graph
returns the graph, so calls can be chained:

```renpy
define profit = graph.Graph(title="Profit").plot([1, 4, 2], label="2025").plot([2, 5, 6], label="2026").legend()
```

Make a graph in a `define` or `default` statement, or in Python, and not in the screen that shows it. A screen is
run again whenever it's updated, and a graph made there would be made and drawn again each time.

- Use `define` for a graph that never changes.
- Use `default` for a graph whose methods the game calls as it's played, so that the changes are saved and rolled
  back.

```renpy
default visitors = graph.Graph(title="Visitors")

label day_end:
    $ visitors.plot(days, counts, label="Museum")
```

A graph can be changed after it has been shown, and is then drawn again. The values given to the methods are copied,
so changing a list afterwards doesn't change the graph.

### Values

The x and y values of a series may be:

- Numbers.
- `datetime.datetime` or `datetime.date` objects, which make an axis of times. A date is the midnight that begins
  it, and a datetime with a time zone is converted to UTC.
- Strings, which label positions along the axis. The first string is at 0, the second at 1, and so on.

The kinds can't be mixed on one axis. A y value of `None` or NaN is a missing value: a gap in a line, or a point or
bar that isn't drawn.

### Text

Text tags work in the title, the labels, and all the other text of a graph. Square brackets do not interpolate.

### Colors

A color is anything Ren'Py accepts as a color, such as `"#c33"`, `"#c338"`, or a `Color`. A series that isn't given
a color takes the next color of the theme's palette.

## graph.Graph

```python
graph.Graph(title=None, xlabel=None, ylabel=None, size=None, theme=None, **properties)
```

A displayable that draws a graph.

| Argument | Meaning |
| --- | --- |
| `title`, `xlabel`, `ylabel` | Strings giving the title of the graph and the labels of its axes. |
| `size` | The (width, height) of the graph. If None, the graph fills the space it's offered, which can be set with the `xysize` property where the graph is added to a screen. Text and lines stay the same size whatever the size of the graph. |
| `theme` | The `graph.Theme` that gives the look of the graph. If None, the graph uses `graph.default_theme` as it is each time the graph is drawn. |

Other keyword arguments are position properties of the displayable, like `xalign`.

A graph is one kind of graph: line, scatter, and bar series share a graph, but can't be mixed with a pie chart or a
radar plot. The `kind` property is `"cartesian"` for a graph with line, scatter, or bar series, `"pie"`, `"radar"`,
or None when nothing has been added.

Methods raise `ValueError` when given values they can't use.

### plot

```python
plot(x, y=None, label=None, color=None, linewidth=None, linestyle="-", marker=None, markersize=None, fill=None)
```

Adds a line through the points with the given `x` and `y` values. If only one sequence is given, it is the y values,
and the x values are 0, 1, 2, and so on.

| Argument | Meaning |
| --- | --- |
| `label` | The name of the line in the legend. If None, it isn't in the legend. |
| `color` | The color of the line. If None, the next color of the theme's palette. |
| `linewidth` | The width of the line, where None is the theme's. 0 draws only the markers. |
| `linestyle` | `"-"` for a solid line, `"--"` for dashes, `":"` for dots, `"-."` for dashes and dots, or a tuple of the lengths, in pixels, that are alternately drawn and skipped. |
| `marker` | None, or the shape drawn at each point: `"o"`, `"s"`, `"^"`, `"v"`, `"D"`, `"x"`, `"+"`, or `"*"`. |
| `markersize` | The size of the markers, where None is the theme's. |
| `fill` | None, or the opacity, from 0 to 1, that the area between the line and 0 is filled with. |

### scatter

```python
scatter(x, y, label=None, color=None, marker="o", size=None)
```

Adds a marker at each of the points with the given `x` and `y` values.

| Argument | Meaning |
| --- | --- |
| `label`, `color` | As for `plot`. |
| `marker` | The shape of the markers, from those `plot` takes. |
| `size` | The size of the markers: None for the theme's, a number, or a sequence with a number for each point. |

### bar

```python
bar(x, height, label=None, color=None, width=0.8, stack=None)
```

Adds a bar at each of the `x` values, with the given `height`, a sequence of numbers. The bars of each call are drawn
beside those of the other calls, unless `stack` is given.

| Argument | Meaning |
| --- | --- |
| `label`, `color` | As for `plot`. |
| `width` | The fraction of the distance between adjacent x values that the bars at one x value fill, together. More than 0, and at most 1. |
| `stack` | If not None, a string or number that names a stack. The bars of calls that give the same stack are stacked on top of each other, with negative bars stacked below 0. Each stack is drawn beside the other stacks, and the bars that aren't stacked. |

```renpy
define fruit = (graph.Graph(title="Fruit Sold")
    .bar(["Mon", "Tue", "Wed"], [3, 5, 4], label="Apples", stack="fruit")
    .bar(["Mon", "Tue", "Wed"], [2, 1, 6], label="Pears", stack="fruit")
    .legend())
```

### pie

```python
pie(values, labels=None, colors=None, startangle=90, counterclock=True, explode=None, fmt=None, hole=0.0)
```

Makes the graph a pie chart, with a slice for each of `values`, which are numbers that are 0 or more. A graph can
have one pie, and a graph with a pie can't have anything else.

| Argument | Meaning |
| --- | --- |
| `labels` | None, or a sequence with a string or None for each slice. The labels are drawn around the pie, or in the legend when `legend` has been called. |
| `colors` | None, or a sequence of colors that the slices are given in turn, in place of the theme's palette. |
| `startangle` | The angle the first slice starts at, in degrees counterclockwise from the right. |
| `counterclock` | If true, the slices follow each other counterclockwise. If false, clockwise. |
| `explode` | None, a number, or a sequence with a number for each slice, giving how far the slice is moved out from the center, as a fraction of the radius. |
| `fmt` | None, or a format string that is given the percentage of each slice, and makes the text that's written on it, like `"{:.0f}%"`. |
| `hole` | The radius of a hole in the middle of the pie, as a fraction of the radius, from 0 to 0.95. This makes a donut. |

### radar

```python
radar(labels, values, label=None, color=None, linewidth=None, linestyle="-", marker=None, fill=0.25)
```

Makes the graph a radar plot, and adds a series to it. A radar plot has a spoke for each of `labels`, a sequence of
three or more strings, and the series has a point on each spoke, at the distance given by the matching one of
`values`, a sequence of numbers. Each call must give the same labels.

`ylim` and `yticks` set the limits and the rings of a radar plot.

| Argument | Meaning |
| --- | --- |
| `label`, `color`, `linewidth`, `linestyle`, `marker` | As for `plot`. |
| `fill` | The opacity that the inside of the series is filled with. 0 or None doesn't fill it. |

### xlim, ylim

```python
xlim(lo=None, hi=None)
ylim(lo=None, hi=None)
```

Set the limits of an axis. `ylim` also sets the limits of the distance from the center of a radar plot. Each of `lo`
and `hi` is a number, a datetime or date on an axis of times, or None to have that limit chosen to fit the data. On
an axis of strings, the first string is at 0, the second at 1, and so on. Limits that are too close together to place
the data between are moved apart.

### xticks, yticks

```python
xticks(ticks=None, labels=None, fmt=None)
yticks(ticks=None, labels=None, fmt=None)
```

Set the ticks of an axis. `yticks` also sets the rings of a radar plot.

| Argument | Meaning |
| --- | --- |
| `ticks` | A sequence of the values that have ticks, which replace the ones that are chosen automatically. On an axis of strings, these are some of the strings. Ticks that are outside the limits aren't drawn. If None, the ticks are chosen automatically. |
| `labels` | The text of each of `ticks`: a sequence of strings, or a function that is called with each tick as it was given, and returns a string. If None, the text is made from the tick. Labels can only be given along with ticks. |
| `fmt` | A format string that makes the text of a tick that isn't given by `labels`. On an axis of numbers it is given the number, as in `"{:.1f}%"`, and on an axis of times it is a `strftime` format, like `"%H:%M"`. A `strftime` format that has braces in it has to be set after the times are added to the graph, as until then it is checked as a format for numbers. |

### title, xlabel, ylabel

```python
title(text)
xlabel(text)
ylabel(text)
```

Set the title of the graph, and the labels of its axes. Each takes a string or None.

### legend

```python
legend(loc="upper right", show=True)
```

Shows a legend, with an entry for each series that was given a label, or each labelled slice of a pie. A graph has no
legend until this is called.

| Argument | Meaning |
| --- | --- |
| `loc` | Where the legend is. `"right"` and `"bottom"` put it beside or below the plot. To put it inside the plot, give one of `"upper"`, `"center"`, and `"lower"`, followed by one of `"left"`, `"center"`, and `"right"`, like `"upper left"`. |
| `show` | If false, the legend is hidden. |

### grid

```python
grid(show=True, axis="both")
```

Shows or hides the grid.

| Argument | Meaning |
| --- | --- |
| `show` | True to show the grid, False to hide it, or None to do what the theme says. |
| `axis` | `"both"`, `"x"` for only the lines at the ticks of the x axis, or `"y"`. |

### on_hover

```python
on_hover(callback)
```

Has `callback` called when the mouse moves, while it is over the plot of a graph that has lines. It is called with a
`graph.Location`. When the mouse moves and has left the plot, it is called once with None. What it returns is
ignored. None removes the function. On a touch screen, it is called while a finger is dragged over the plot.

See [Following the mouse](#following-the-mouse) for how to use it.

### on_click

```python
on_click(callback)
```

Has `callback` called when the plot of a graph that has lines is clicked or tapped: when the mouse button is pressed
and then released over it. It is called with a `graph.Location`. If it returns a value other than None, the
interaction ends with that value, as it does for an action. Otherwise the click does nothing else, such as advancing
the game. None removes the function.

Ren'Py gives a click to what is on top first, so a graph that is clicked should be in a screen, where it is above the
dialogue, and not under a button.

## Following the mouse

A line graph can tell the game where the mouse is over it, and when it's clicked. The graph draws nothing itself: the
functions given to `on_hover` and `on_click` are called with a `graph.Location`, and the game draws what it wants
from that.

```renpy
init python:
    class Pointer(NoRollback):
        location = None

    pointer = Pointer()

    def show_sales(location):
        pointer.location = location
        renpy.restart_interaction()

    def forget_sales():
        pointer.location = None

    config.after_load_callbacks.append(forget_sales)

define sales = graph.Graph().plot([3, 5, 4, 8], label="Apples").on_hover(show_sales)

screen sales():
    fixed:
        xysize (600, 400)

        add sales

        if pointer.location:
            for line in pointer.location.lines:
                if line.pos is not None:
                    add Solid(line.color, xysize=(12, 12)):
                        pos (int(line.pos[0]), int(line.pos[1]))
                        anchor (0.5, 0.5)
```

The positions in a `graph.Location` are floats, in pixels from the top left of the graph. Convert them with `int`
before using them as a `pos`, where Ren'Py takes a float as a fraction of the available area.

Things to know:

- Such a graph should be in a screen, and shown once, at one size.
- Where the mouse is isn't part of the story, so keep what the function is given in an object that rollback leaves
  alone, like the `NoRollback` object above. The function isn't called when the game is rolled back or loaded.
- The function can be called with None at any time. It isn't called when the graph is hidden, or the game is loaded,
  with the mouse over it, so set what it stored to None when hiding the graph, and in a function added to
  `config.after_load_callbacks`.
- To have a screen show what was stored, call `renpy.restart_interaction`.
- If the graph is in a variable that is saved, such as one made by `default`, the function must be one that can be
  saved, which a lambda isn't.

### graph.Location

Where the mouse is over the plot of a line graph.

| Field | Meaning |
| --- | --- |
| `pos` | The (x, y) position of the mouse, in pixels from the top left of the graph. |
| `x`, `y` | The values at the mouse along each axis: a float, a `datetime.datetime`, or the nearest of the strings of an axis of strings. A time is a datetime without a time zone, in UTC if the times plotted had time zones. One is None for a time that a datetime can't hold. |
| `lines` | A tuple with a `graph.LineLocation` for each line of the graph, in the order they were added. |

### graph.LineLocation

Where one line of a graph is, at the mouse.

| Field | Meaning |
| --- | --- |
| `index` | The number of the line among the series of the graph, in the order they were added, from 0. |
| `label`, `color` | The label the line was given, which may be None, and the `Color` it's drawn in. |
| `point` | The number, among the values given to `plot`, of the point of the line that is nearest the mouse along the x axis, of those that have a y value. Of two that are as near, it's the first. This is None when the line has no points, as are the fields below. |
| `x`, `y` | The values of that point: a float, a `datetime.datetime`, or a string, as each axis has. A time is a datetime without a time zone, whatever was plotted: a date is the midnight that begins it, and a datetime that had a time zone is in UTC. One is None for a time that a datetime can't hold. |
| `pos` | The (x, y) position of that point, in pixels from the top left of the graph. A point that's outside the limits of the graph is outside the plot. |
| `interpolated` | The y value of the line at the mouse, on the first of the line's segments that passes the mouse's x. This is None when no segment does, as it is past the ends of the line and in a gap, and when the y axis has strings. |
| `interpolated_pos` | The (x, y) position of the line at the mouse, in pixels from the top left of the graph, or None when no segment passes the mouse's x. |

## graph.Theme

```python
graph.Theme(**properties)
```

The look of a graph. A theme is given keyword arguments that replace the defaults below, and can't be changed once it
has been created. Its `copy` method takes the same keyword arguments, and returns a new theme that differs from it in
those.

A graph that isn't given a theme uses `graph.default_theme`, which a game can replace to restyle all of its graphs:

```renpy
define graph.default_theme = graph.Theme(palette=["#c33", "#3c3"], background="#000", text_size=24)

define graph.big = graph.default_theme.copy(text_size=36)
define totals = graph.Graph(theme=graph.big).bar(["A", "B"], [3, 5])
```

| Property | Default | Meaning |
| --- | --- | --- |
| `palette` | Eight colors that colorblind people can tell apart. | The colors of the series of a graph, and of the slices of a pie, when one isn't given a color. The colors are used in order, and repeat. |
| `background` | None | The color that fills the whole graph. None leaves it transparent. |
| `plot_background` | None | The color that fills the area the data is drawn in. None leaves it transparent. |
| `axis_color` | None | The color of the axes and tick marks. None is the color of the text. |
| `axis_width` | 2 | The width of the axes and tick marks. |
| `spines` | `("left", "bottom")` | The sides of the plot that have a line drawn along them, from `"left"`, `"bottom"`, `"right"`, and `"top"`. |
| `grid_color` | None | The color of the grid. None is the color of the text, mostly transparent. |
| `grid_width` | 1 | The width of the grid lines. |
| `grid_linestyle` | `"-"` | The line style of the grid, as `plot` takes it. |
| `show_grid` | True | If a graph has a grid when `grid` hasn't been called. |
| `tick_length` | 6 | The length of the tick marks. |
| `max_ticks` | 7 | The most ticks that are chosen for an axis. |
| `linewidth` | 3 | The width of lines that aren't given one. |
| `markersize` | 10 | The size of markers that aren't given one. |
| `bar_outline_color` | None | The color of the line around each bar. None draws no line. |
| `bar_outline_width` | 0 | The width of the line around each bar. 0 draws no line. |
| `pie_outline_color` | None | The color of the line around each slice of a pie. None draws no line. |
| `pie_outline_width` | 2 | The width of the line around each slice of a pie. 0 draws no line. |
| `padding` | 12 | The space between the edge of the graph and what's in it. |
| `spacing` | 8 | The space between the parts of the graph. |
| `legend_background` | None | The color that fills the legend, or None. |
| `legend_outline_color` | None | The color of the line around the legend, or None. |
| `legend_padding` | 8 | The space inside the legend. |
| `font` | None | The font of the text. None takes it from `style.default`, so that graphs match the game they're in. |
| `text_color` | None | The color of the text. None takes it from `style.default`. |
| `text_size` | None | The size of the text. None takes it from `style.default`. |
| `title_properties` | `{}` | A dict of text style properties for the title, applied over the font, color, and size above. |
| `label_properties` | `{}` | The same, for the axis labels. |
| `tick_properties` | `{}` | The same, for the tick labels, and the labels around pie and radar graphs. |
| `legend_properties` | `{}` | The same, for the legend. |
| `value_properties` | `{}` | The same, for the values written on pie slices. |

Unless its dict has a `size`, the title is `text_size`, the axis labels 0.8 times that, and the other text 0.7 times
it.
