# A graphing library for Ren'Py, inspired by matplotlib.pyplot. Copy the directory this file is in to a game's
# game/libs/ directory. README.md, beside this file, is the reference documentation.
#
# A graph is a displayable, made by creating a graph.Graph and calling its methods:
#
#     define sales = graph.Graph(title="Sales", ylabel="Units").plot([3, 5, 4, 8], label="Apples").legend()
#
#     screen sales():
#         add sales xysize (600, 400)
#
# Graph has line graphs (plot), scatter plots (scatter), bar graphs (bar, side by side or stacked), pie charts (pie),
# and radar plots (radar). The x and y values may be numbers, datetime.datetime or datetime.date objects, or strings
# that label the positions along an axis.
#
# The look of every graph comes from a graph.Theme. To restyle all the graphs in a game:
#
#     define graph.default_theme = graph.Theme(palette=["#c33", "#3c3"], background="#000", text_size=24)
#
# Make a graph in a define or default statement, or in Python, and not in the screen that shows it: a screen is run
# again whenever it's updated, and a graph made there would be made and drawn again each time. Use define for a
# graph that never changes, and default for one whose methods the game calls as it's played, so that the changes
# are saved and rolled back.
#
# A line graph can tell the game where the mouse is over it, and when it's clicked. The functions given to on_hover
# and on_click are called with a graph.Location, which has the values at the mouse and, for each line, its nearest
# point and where the line passes the mouse. The game draws what it wants with those:
#
#     init python:
#         class Pointer(NoRollback):
#             location = None
#
#         pointer = Pointer()
#
#         def show_sales(location):
#             pointer.location = location
#             renpy.restart_interaction()
#
#     define sales = graph.Graph().plot([3, 5, 4, 8]).on_hover(show_sales)
#
# A screen that adds the graph then draws what it likes from pointer.location, the last location the graph gave,
# which is None once the mouse has moved off the plot. Where the mouse is isn't part of the story, which is why
# it's kept in an object that rollback leaves alone. The graph says nothing when it is hidden or the game is loaded
# with the mouse over it, so a game sets pointer.location to None itself when it hides the graph, and in a function
# it adds to config.after_load_callbacks. Such a graph should be in a screen, and shown once, at one size.
#
# This file requires a version of Ren'Py that has the Canvas displayable.
#
# Ren'Py ignores the lines before the block below, which tell editors and type checkers what the names are.

import renpy.exports as renpy

"""renpy
init -100 python in graph:
"""

import datetime
import math
from fractions import Fraction
from itertools import pairwise

from store import Canvas, Color, Text, python_list, python_object, style  # type: ignore

import pygame

# The time that time values are measured from.
EPOCH = datetime.datetime(1970, 1, 1)

# The number of seconds in a day.
DAY = 86400.0

# The dash patterns of the named line styles, as lengths that are drawn and skipped, in multiples of the line width.
# None is a solid line.
LINESTYLES = {
    "-": None,
    "--": (4.0, 2.5),
    ":": (1.0, 2.0),
    "-.": (6.0, 2.5, 1.0, 2.5),
}

# The marker shapes that can be drawn.
MARKERS = ("o", "s", "^", "v", "D", "x", "+", "*")

# The words that place a legend inside the plot, and the fraction of the free space that is before the legend.
LEGEND_WORDS = {"upper": 0.0, "lower": 1.0, "left": 0.0, "right": 1.0, "center": 0.5}

# The roles text can have, and the size of each relative to the theme's text size.
TEXT_ROLES = {"title": 1.0, "label": 0.8, "tick": 0.7, "legend": 0.7, "value": 0.7}

# The steps between time ticks that are a fixed number of seconds, followed by those that are a number of months,
# and of years.
TIME_STEPS = (
    0.001,
    0.002,
    0.005,
    0.01,
    0.02,
    0.05,
    0.1,
    0.2,
    0.5,
    1,
    2,
    5,
    10,
    15,
    30,
    60,
    120,
    300,
    600,
    900,
    1800,
    3600,
    7200,
    10800,
    21600,
    43200,
    86400,
    172800,
    604800,
)
MONTH_STEPS = (1, 2, 3, 6)
YEAR_STEPS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)

# The multiples of a power of ten that are steps between numeric ticks.
NICE_STEPS = (1.0, 2.0, 2.5, 5.0)

# The format of the times at ticks that are less than a second apart. This is not all a strftime format:
# format_time writes the milliseconds in place of its last part, which strftime has no code for.
SUBSECOND_FORMAT = "%H:%M:%S.<milliseconds>"

# The least span of an axis of times, in seconds. Ticks are no closer than a millisecond, so this always has one.
# It is under two milliseconds because the difference between two times that far apart isn't exactly that.
LEAST_TIME_SPAN = 0.0015

# The largest float, as a whole number.
LARGEST_FLOAT = int(1.7976931348623157e308)

# The largest magnitude a number on an axis can have. Past this, the arithmetic that places ticks can overflow.
LARGEST = 1e100


###############################################################################
# Values.


def is_missing(value):
    """
    Returns true if `value` is None or NaN, which mark a missing value in a series.
    """

    return value is None or (isinstance(value, float) and math.isnan(value))


def classify_values(values):
    """
    Returns the kind of the values that are not missing: "number", "time" for datetime and date objects, or
    "label" for strings. Returns None when every value is missing. Raises ValueError when the kinds are mixed,
    or a value is of another type.
    """

    kind = None

    for v in values:
        if is_missing(v):
            continue

        if isinstance(v, str):
            k = "label"
        elif isinstance(v, (datetime.datetime, datetime.date)):
            k = "time"
        elif isinstance(v, (int, float)):
            k = "number"
        else:
            raise ValueError(f"{v!r} is not a number, a date or time, or a string.")

        if kind is None:
            kind = k
        elif kind != k:
            raise ValueError("Numbers, dates and times, and strings can't be mixed on one axis.")

    return kind


def convert_time(value):
    """
    Returns the datetime or date `value` as a number of seconds since 1970. A datetime without a time zone is
    taken as it is, so that a day is always 86400 seconds long, and a date is the midnight that begins it. A
    number is returned unchanged.
    """

    if isinstance(value, datetime.datetime):
        if value.tzinfo is not None:
            value = value.astimezone(datetime.UTC).replace(tzinfo=None)

        return (value - EPOCH).total_seconds()

    if isinstance(value, datetime.date):
        return (datetime.datetime(value.year, value.month, value.day) - EPOCH).total_seconds()

    return float(value)


def format_time(seconds, fmt):
    """
    Formats `seconds`, a time as convert_time returns it, with the strftime format `fmt`. Returns an empty string
    for a time that is outside the years a datetime can have, or that the format can't be used with.
    """

    try:
        if fmt == SUBSECOND_FORMAT:
            time = EPOCH + datetime.timedelta(milliseconds=round(seconds * 1000.0))
            return time.strftime("%H:%M:%S.") + f"{time.microsecond // 1000:03d}"

        return (EPOCH + datetime.timedelta(seconds=seconds)).strftime(fmt)
    except (OverflowError, ValueError):
        return ""


def convert_values(values, name, missing=False):
    """
    Checks the values of one axis of a series, and returns (kind, values), where kind is as classify_values
    returns it and values is a tuple of floats, strings, and None for each missing value.

    `name`
        What the values are called in an error message.

    `missing`
        If true, None and NaN are allowed, and mark missing values. Otherwise, they raise ValueError.
    """

    values = tuple(values)
    kind = classify_values(values)
    rv = []

    for v in values:
        if is_missing(v):
            if not missing:
                raise ValueError(f"{name} can't have missing values.")

            rv.append(None)
            continue

        if kind == "time":
            v = convert_time(v)
        elif kind == "number":
            v = float(v)

            if abs(v) > LARGEST:
                raise ValueError(f"{name} can't be infinite, or more than 1e100 from 0.")

        rv.append(v)

    return kind, tuple(rv)


def convert_limit(value, name):
    """
    Checks one end of an axis's limits, and returns it as a float, or None when `value` is None.
    """

    if value is None:
        return None

    if isinstance(value, (datetime.datetime, datetime.date)):
        return convert_time(value)

    if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= LARGEST:
        raise ValueError(f"{name} must be a number that is at most 1e100 from 0, a date, or a time, not {value!r}.")

    return float(value)


def convert_color(color):
    """
    Returns `color` as a Color, or None when it is None. Raises ValueError when it isn't a color.
    """

    if color is None:
        return None

    try:
        return Color(color)
    except Exception:
        raise ValueError(f"{color!r} is not a color.")


def convert_linestyle(linestyle):
    """
    Checks a line style, and returns its dash pattern in pixels per unit of line width for a named style, as a
    ("scaled", pattern) pair, ("fixed", pattern) for a tuple of pixel lengths, or None for a solid line.
    """

    if isinstance(linestyle, str):
        if linestyle not in LINESTYLES:
            raise ValueError(f"{linestyle!r} is not a line style. The line styles are '-', '--', ':', and '-.'.")

        pattern = LINESTYLES[linestyle]

        if pattern is None:
            return None

        return ("scaled", pattern)

    try:
        pattern = tuple(float(i) for i in linestyle)
    except Exception:
        raise ValueError(f"{linestyle!r} is not a line style.")

    if not pattern or not all(math.isfinite(i) and i > 0 for i in pattern):
        raise ValueError(f"The lengths in the line style {linestyle!r} must be more than 0.")

    return ("fixed", pattern)


def scale_pattern(linestyle, linewidth):
    """
    Returns the dash pattern, in pixels, of a line style that convert_linestyle returned when it is drawn
    `linewidth` wide, or None for a solid line.
    """

    if linestyle is None:
        return None

    how, pattern = linestyle

    if how == "scaled":
        scale = max(1.0, linewidth)
        return tuple(i * scale for i in pattern)

    return pattern


def parse_loc(loc):
    """
    Checks the location of a legend. Returns ("out", "right") or ("out", "bottom") for a legend beside the plot,
    and ("in", x, y) for one inside it, where x and y are the fractions of the free space left of and above it.
    """

    if loc in ("right", "bottom"):
        return ("out", loc)

    words = loc.split() if isinstance(loc, str) else []

    if words == ["center"]:
        return ("in", 0.5, 0.5)

    if len(words) == 2 and words[0] in ("upper", "center", "lower") and words[1] in ("left", "center", "right"):
        return ("in", LEGEND_WORDS[words[1]], LEGEND_WORDS[words[0]])

    raise ValueError(
        f"{loc!r} is not a legend location. Use 'right' or 'bottom', or one of 'upper', 'center', and 'lower' "
        "followed by one of 'left', 'center', and 'right'."
    )


###############################################################################
# Ticks and limits.


def count_decimals(step):
    """
    Returns the number of digits after the decimal point that are needed to write multiples of `step`.
    """

    for d in range(16):
        if abs(round(step, d) - step) <= 1e-9 * abs(step):
            return d

    return 16


def find_nice_step(lo, hi, max_ticks, widen=False):
    """
    Returns the smallest step that is 1, 2, 2.5, or 5 times a power of ten, and that has no more than `max_ticks`
    multiples between `lo` and `hi`. A `max_ticks` of less than 2 is treated as 2.

    `widen`
        If true, the multiples are counted after `lo` and `hi` have been moved outwards to multiples of the step.
        That takes three multiples when `lo` and `hi` are on either side of 0, so a `max_ticks` of less than 3 is
        then treated as 3.
    """

    max_ticks = max(3 if widen else 2, int(max_ticks))
    span = hi - lo

    if not span / max_ticks > 0:
        return 1.0

    exp = math.floor(math.log10(span / max_ticks)) - 1

    while True:
        for m in NICE_STEPS:
            # Dividing gives the exact step where one exists, like 0.1, but the divisor would overflow for the
            # very smallest steps.
            if exp >= 0:
                step = m * 10.0**exp
            elif exp >= -300:
                step = m / 10.0 ** (-exp)
            else:
                step = m * 10.0**exp

            if widen:
                first = math.floor(lo / step + 1e-9)
                last = math.ceil(hi / step - 1e-9)
            else:
                first = math.ceil(lo / step - 1e-9)
                last = math.floor(hi / step + 1e-9)

            if last - first + 1 <= max_ticks:
                return step

        exp += 1


def find_nice_ticks(lo, hi, max_ticks):
    """
    Returns a tuple of at most `max_ticks` evenly spaced round numbers between `lo` and `hi`, inclusive.
    """

    if lo > hi:
        lo, hi = hi, lo

    if lo == hi:
        return (float(lo),)

    step = find_nice_step(lo, hi, max_ticks)
    decimals = count_decimals(step)

    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)

    # Adding 0.0 turns -0.0 into 0.0.
    return tuple(round(i * step, decimals) + 0.0 for i in range(first, last + 1))


def format_number(value, step, largest=None):
    """
    Formats `value` with the digits needed to tell apart numbers that are `step` apart. Numbers that are too large
    or too small to write out are written with an exponent, like 2.5e+20.

    `largest`
        The largest magnitude among the numbers that are written along with this one, such as the ticks of an
        axis, which are then all written the same way. If None, `value` is written on its own.
    """

    step = abs(step)
    scale = max(abs(value), step) if largest is None else max(abs(largest), step)
    largest = max(abs(value), step)

    if step > 0 and (scale >= 1e15 or scale < 1e-4):
        # A step has up to two digits of its own, as 2.5 does, and the format drops the zeros that aren't needed.
        digits = min(16, max(1, math.floor(math.log10(largest / step)) + 3))
        return f"{value:.{digits}g}"

    rv = "{:.{}f}".format(value, count_decimals(step))

    if rv.startswith("-") and float(rv) == 0:
        rv = rv[1:]

    return rv


def find_time_ticks(lo, hi, max_ticks):
    """
    Returns (ticks, format), where ticks is a tuple of at most `max_ticks` times between `lo` and `hi` that fall
    on round milliseconds, seconds, minutes, hours, days, weeks, months, or years, and format is the strftime format
    that suits the step between them. Times are in seconds, as convert_time returns them.
    """

    max_ticks = max(2, int(max_ticks))

    if lo > hi:
        lo, hi = hi, lo

    for step in TIME_STEPS:
        # Weeks begin on Monday, and 1970 began on a Thursday.
        offset = 4 * DAY if step == 604800 else 0.0

        first = math.ceil((lo - offset) / step)
        last = math.floor((hi - offset) / step)

        if last - first + 1 > max_ticks:
            continue

        if step < 1:
            fmt = SUBSECOND_FORMAT
        elif step < 60:
            fmt = "%H:%M:%S"
        elif step >= DAY:
            fmt = "%b %d"
        elif hi - lo > DAY:
            fmt = "%b %d %H:%M"
        else:
            fmt = "%H:%M"

        return tuple(offset + float(i * step) for i in range(first, last + 1)), fmt

    try:
        lo_dt = EPOCH + datetime.timedelta(seconds=lo)
        hi_dt = EPOCH + datetime.timedelta(seconds=hi)
    except OverflowError:
        return (), "%Y"

    # Months are numbered from the year 0, so that a month's number is a multiple of 12 in January.
    lo_month = lo_dt.year * 12 + lo_dt.month - 1
    hi_month = hi_dt.year * 12 + hi_dt.month - 1

    if lo_dt != datetime.datetime(lo_dt.year, lo_dt.month, 1):
        lo_month += 1

    steps = [(i, "%b %Y") for i in MONTH_STEPS] + [(i * 12, "%Y") for i in YEAR_STEPS]

    for step, fmt in steps:
        months = range(-(-lo_month // step) * step, hi_month + 1, step)

        if len(months) <= max_ticks:
            return tuple((datetime.datetime(m // 12, m % 12 + 1, 1) - EPOCH).total_seconds() for m in months), fmt

    return (), "%Y"


def find_least_span(lo, hi, kind):
    """
    Returns the least distance there can be between the limits `lo` and `hi` of an axis of `kind`. Closer limits
    than this leave too little of a float's precision to place ticks and data between them.
    """

    if kind == "time":
        # Far enough from 1970, a float can't tell times LEAST_TIME_SPAN apart.
        return max(LEAST_TIME_SPAN, 4 * math.ulp(max(abs(lo), abs(hi))))

    return max(1e-12, 1e-9 * max(abs(lo), abs(hi)))


def find_limits(lo, hi, kind, user_lo=None, user_hi=None, include_zero=False, nice=True, max_ticks=7):
    """
    Returns the (lo, hi) limits of an axis. The upper limit returned is always more than the lower.

    `lo`, `hi`
        The least and greatest values of the data, or None if there is no data. On a "label" axis, these are the
        positions of the first and last label.

    `kind`
        The kind of the axis: "number", "time", or "label".

    `user_lo`, `user_hi`
        The limits the creator asked for, each of which is used exactly when it is not None. When both are given
        and are closer together than find_least_span, they are moved apart, around their middle. ValueError is
        raised when both are given and the upper isn't more than the lower.

    `include_zero`
        If true, a numeric axis is extended to include 0, as it is for bars.

    `nice`
        If true, the ends of a numeric axis are moved outwards to round numbers.

    `max_ticks`
        The number of ticks the round numbers are chosen for.
    """

    if lo is None or hi is None:
        if kind == "time":
            lo, hi = 0.0, DAY
        elif kind == "label":
            lo, hi = -0.5, 0.5
        else:
            lo, hi = 0.0, 1.0

    elif kind == "label":
        lo, hi = lo - 0.5, hi + 0.5

    else:
        if include_zero and kind == "number":
            lo, hi = min(lo, 0.0), max(hi, 0.0)

        least = find_least_span(lo, hi, kind)

        if lo == hi:
            widen = max(DAY if kind == "time" else 0.5, least)
            lo, hi = lo - widen, hi + widen

        elif hi - lo < least:
            # The axis is widened around the middle of data that is this close together.
            middle = lo + (hi - lo) / 2.0
            lo, hi = middle - least, middle + least

        elif nice and kind == "number":
            step = find_nice_step(lo, hi, max_ticks, widen=True)
            decimals = count_decimals(step)

            lo = round(math.floor(lo / step + 1e-9) * step, decimals)
            hi = round(math.ceil(hi / step - 1e-9) * step, decimals)

    span = hi - lo

    if user_lo is not None:
        lo = user_lo

    if user_hi is not None:
        hi = user_hi

    least = find_least_span(lo, hi, kind)

    if user_lo is not None and user_hi is not None:
        if not hi > lo:
            raise ValueError("The lower limit of an axis must be less than the upper limit.")

        if hi - lo < least:
            middle = lo + (hi - lo) / 2.0
            lo, hi = middle - least, middle + least

    elif not hi - lo >= least:
        # The limit that wasn't asked for is put the span of the data past the one that was.
        span = max(span, 2 * least)

        if user_lo is not None:
            hi = lo + span
        else:
            lo = hi - span

    return float(lo), float(hi)


def resolve_ticks(kind, lo, hi, categories, spec, max_ticks):
    """
    Returns the ticks of an axis, as a tuple of (position, label) pairs that are between `lo` and `hi`.

    `categories`
        The labels of a "label" axis, in order of position.

    `spec`
        The (ticks, labels, format) the creator asked for, each of which may be None.
    """

    ticks, labels, fmt = spec
    time_fmt = fmt

    if ticks is None:
        if kind == "label":
            ticks = tuple(float(i) for i in range(len(categories)))
        elif kind == "time":
            ticks, time_fmt = find_time_ticks(lo, hi, max_ticks)
            time_fmt = fmt or time_fmt
        else:
            ticks = find_nice_ticks(lo, hi, max_ticks)

        step = find_nice_step(lo, hi, max_ticks)

    else:
        step = None

        if kind == "time" and fmt is None:
            time_fmt = find_time_ticks(lo, hi, max_ticks)[1]

    slack = (hi - lo) * 1e-9
    rv = []

    # The largest of the automatic ticks, which decides how all of them are written.
    largest = max([abs(t) for t in ticks if not isinstance(t, str)], default=0.0)

    for i, t in enumerate(ticks):
        if isinstance(t, str):
            if t not in categories:
                continue

            t = float(categories.index(t))

        if not lo - slack <= t <= hi + slack:
            continue

        if labels is not None:
            label = labels[i]
        elif kind == "label" and t == int(t) and 0 <= t < len(categories):
            label = categories[int(t)]
        elif kind == "time":
            label = format_time(t, time_fmt)
        elif fmt is not None:
            label = fmt.format(t)
        elif step is not None:
            label = format_number(t, step, largest)
        else:
            # A tick that was asked for is written with all the digits that tell it from the ones near it.
            label = f"{t:.12g}"

        rv.append((t, label))

    return tuple(rv)


###############################################################################
# Geometry.


def map_value(v, lo, hi, p0, p1):
    """
    Returns where the value `v` is, in pixels, along an axis that has the value `lo` at `p0` and `hi` at `p1`.
    """

    return p0 + (v - lo) / (hi - lo) * (p1 - p0)


def unmap_value(p, lo, hi, p0, p1):
    """
    Returns the value at `p`, in pixels, along an axis that has the value `lo` at `p0` and `hi` at `p1`. This is
    the inverse of map_value.
    """

    return lo + (p - p0) / (p1 - p0) * (hi - lo)


def restore_value(v, kind, categories):
    """
    Returns the position `v` along an axis of `kind` as a value of the kind that was plotted on it: a float, a
    datetime.datetime without a time zone that convert_time gives that position, or one of the strings in `categories`, the
    nearest, where halfway between two is the later.
    Returns None for a time that a datetime can't hold, and when an axis of strings has no strings.
    """

    if kind == "time":
        try:
            return EPOCH + datetime.timedelta(seconds=v)
        except OverflowError:
            return None

    if kind == "label":
        if not categories:
            return None

        return categories[int(min(max(math.floor(v + 0.5), 0), len(categories) - 1))]

    return float(v)


def find_crossing(p0, p1, axis, bound):
    """
    Returns the point where the line through `p0` and `p1` has the coordinate `bound` on `axis`, 0 for x and 1 for
    y. The two points must differ on that axis. That coordinate of the result is exactly `bound`.

    When a point is so far away that floats would lose the place of the crossing, it is worked out exactly, with
    fractions, which is slower.
    """

    other = 1 - axis

    if max(abs(p0[0]), abs(p0[1]), abs(p1[0]), abs(p1[1])) > 1e9:
        a0, b0, a1, b1, at = (Fraction(i) for i in (p0[axis], p0[other], p1[axis], p1[other], bound))
        exact = b0 + (at - a0) * (b1 - b0) / (a1 - a0)

        # A crossing beyond what a float can hold is outside anything that is drawn.
        value = float(max(min(exact, LARGEST_FLOAT), -LARGEST_FLOAT))
    else:
        value = p0[other] + (bound - p0[axis]) * (p1[other] - p0[other]) / (p1[axis] - p0[axis])

    return (bound, value) if axis == 0 else (value, bound)


def clip_segment(p0, p1, rect):
    """
    Returns the part of the line from `p0` to `p1` that is inside `rect`, an (x0, y0, x1, y1) tuple, as a pair of
    points, or None if no part of it is. Both points are always inside `rect`.
    """

    # Each edge of the rectangle in turn cuts off the part of the line that is outside it. Whether a point is
    # outside is decided from its own coordinates, which is right however far away the other point is.
    for axis, bound, sign in ((0, rect[0], 1), (0, rect[2], -1), (1, rect[1], 1), (1, rect[3], -1)):
        out0 = (p0[axis] - bound) * sign < 0
        out1 = (p1[axis] - bound) * sign < 0

        if out0 and out1:
            return None

        if out0:
            p0 = find_crossing(p0, p1, axis, bound)
        elif out1:
            p1 = find_crossing(p0, p1, axis, bound)

    def clamp(p):
        return (min(max(p[0], rect[0]), rect[2]), min(max(p[1], rect[1]), rect[3]))

    return clamp(p0), clamp(p1)


def clip_polyline(points, rect):
    """
    Returns the parts of the line through `points` that are inside `rect`, an (x0, y0, x1, y1) tuple, as a list of
    runs, each a list of two or more points. A None in `points` is a gap, where the line is broken. A point with a
    gap or the end of the line on both sides of it is not part of a line, and is dropped.
    """

    rv = []
    run = None

    for i in range(len(points) - 1):
        p0 = points[i]
        p1 = points[i + 1]

        if p0 is None or p1 is None:
            run = None
            continue

        if p0 == p1:
            continue

        clipped = clip_segment(p0, p1, rect)

        if clipped is None or clipped[0] == clipped[1]:
            run = None
            continue

        start, end = clipped

        if run is not None and run[-1] == start:
            run.append(end)
        else:
            run = [start, end]
            rv.append(run)

        if end != p1:
            run = None

    return rv


def split_dashes(points, pattern):
    """
    Returns the dashes of a dashed line through `points`, as a list of lists of two or more points. A dash that
    goes around a corner of the line includes the corner.

    `pattern`
        The lengths, in pixels, that are alternately drawn and skipped. A length under 1 is treated as 1.
    """

    pattern = [max(1.0, float(i)) for i in pattern]

    if len(pattern) % 2:
        pattern = pattern + pattern

    rv = []
    index = 0
    remaining = pattern[0]
    dash = [points[0]]

    def add(p):
        if dash[-1] != p:
            dash.append(p)

    for i in range(len(points) - 1):
        ax, ay = points[i]
        bx, by = points[i + 1]

        length = math.hypot(bx - ax, by - ay)
        done = 0.0

        while length - done > remaining:
            done += remaining
            p = (ax + (bx - ax) * done / length, ay + (by - ay) * done / length)

            if index % 2 == 0:
                add(p)

                if len(dash) >= 2:
                    rv.append(dash)

            dash = [p]

            index = (index + 1) % len(pattern)
            remaining = pattern[index]

        remaining -= length - done

        if index % 2 == 0:
            add((bx, by))

    if index % 2 == 0 and len(dash) >= 2:
        rv.append(dash)

    return rv


def thin_labels(positions, sizes, gap):
    """
    Chooses which of the labels along an axis are drawn, so that they don't overlap. Returns the indexes of the
    labels to draw: every one, or every second one, and so on, starting with the first.

    `positions`
        The position of the center of each label along the axis, in order.

    `sizes`
        The size of each label along the axis.

    `gap`
        The least space between two labels that are drawn.
    """

    count = len(positions)

    for every in range(1, count + 1):
        kept = list(range(0, count, every))

        for a, b in pairwise(kept):
            if abs(positions[b] - positions[a]) < (sizes[a] + sizes[b]) / 2.0 + gap:
                break
        else:
            return kept

    return []


def clamp_rect(x0, y0, x1, y1, rect):
    """
    Returns the part of the rectangle with corners (`x0`, `y0`) and (`x1`, `y1`) that is inside `rect`, as an
    (x, y, width, height) tuple, or None if none of it is, or it has no area.
    """

    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)

    x0 = max(x0, rect[0])
    y0 = max(y0, rect[1])
    x1 = min(x1, rect[2])
    y1 = min(y1, rect[3])

    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None

    return (x0, y0, x1 - x0, y1 - y0)


def layout_bars(bars, step):
    """
    Returns the rectangles of the bars of a graph, in the units of its axes, as a list of (index, x0, x1, y0, y1)
    tuples, where index is the index of the bar's series in `bars`.

    `bars`
        A list of (x, heights, width, stack) tuples, one for each series of bars. x and heights are sequences of
        numbers, and a height of None is a missing bar. Bars with the same stack, other than None, are stacked,
        with positive bars going up from 0 and negative ones going down. The stacks, and each series with a stack
        of None, are drawn side by side.

    `step`
        The distance between adjacent bars of one series. The widest series's width is the fraction of this that
        all of the side by side bars share equally. A narrower series is centered in its share, so that the bars
        of a stack line up.
    """

    slots = []

    for i, (_x, _heights, _width, stack) in enumerate(bars):
        key = (i,) if stack is None else ("stack", stack)

        if key not in slots:
            slots.append(key)

    rv = []
    tops = {}

    widest = max([bar[2] for bar in bars], default=0.0)
    slot_width = widest * step / len(slots) if slots else 0.0

    for i, (xs, heights, width, stack) in enumerate(bars):
        key = (i,) if stack is None else ("stack", stack)
        slot = slots.index(key)

        bar_width = width * step / len(slots)

        for x, h in zip(xs, heights):
            if h is None:
                continue

            x0 = x - widest * step / 2 + slot * slot_width + (slot_width - bar_width) / 2

            sign = h >= 0
            base = tops.get((key, x, sign), 0.0)
            tops[key, x, sign] = base + h

            rv.append((i, x0, x0 + bar_width, base, base + h))

    return rv


def find_bar_step(bars, default):
    """
    Returns the least distance between two different x positions of the bars in `bars`, a list as layout_bars
    takes, or `default` if there are less than two positions.
    """

    xs = sorted({x for bar in bars for x in bar[0]})
    gaps = [b - a for a, b in pairwise(xs)]

    return min(gaps) if gaps else default


def layout_fill(points, baseline, rect):
    """
    Returns the triangles that fill the area between the line through `points` and the horizontal line at the y
    coordinate `baseline`, limited to `rect`, an (x0, y0, x1, y1) tuple. The triangles are a flat list of points,
    three for each triangle. A None in `points` is a gap in the line, which is not filled.

    Each part of the line is filled separately, and is split where it crosses the baseline, so the result is right
    even if the line crosses the baseline or turns back on itself.
    """

    x0, y0, x1, y1 = rect
    baseline = min(max(baseline, y0), y1)

    rv = []

    def clamp(y):
        return min(max(y, y0), y1)

    for i in range(len(points) - 1):
        a = points[i]
        b = points[i + 1]

        if a is None or b is None:
            continue

        if a[0] > b[0]:
            a, b = b, a

        if a[0] == b[0] or b[0] <= x0 or a[0] >= x1:
            continue

        # Limit the segment to the horizontal extent of the rectangle.
        if a[0] < x0:
            a = find_crossing(a, b, 0, x0)

        if b[0] > x1:
            b = find_crossing(a, b, 0, x1)

        # Split it where it crosses the baseline, and the top and bottom of the rectangle.
        cuts = [a, b]

        for y in (baseline, y0, y1):
            if min(a[1], b[1]) < y < max(a[1], b[1]):
                cuts.append(find_crossing(a, b, 1, y))

        # The cuts are put in order along the segment, which goes from left to right. Where it is so steep that
        # two of them have the same x, their y says which comes first.
        rising = 1.0 if b[1] >= a[1] else -1.0
        cuts.sort(key=lambda p: (p[0], p[1] * rising))

        for p, q in pairwise(cuts):
            px, py = min(max(p[0], x0), x1), clamp(p[1])
            qx, qy = min(max(q[0], x0), x1), clamp(q[1])

            if px == qx or (py == baseline and qy == baseline):
                continue

            if py != baseline:
                rv.extend(((px, py), (qx, qy), (px, baseline)))

            if qy != baseline:
                rv.extend(((qx, qy), (qx, baseline), (px, baseline)))

    return rv


def layout_pie(values, startangle=90.0, counterclock=True):
    """
    Returns the slices of a pie chart as a tuple of (start, end) angles, one for each of `values`, in degrees
    clockwise from the positive x axis, as Canvas.arc takes them. Returns an empty tuple if the values add up to 0.

    `startangle`
        The angle the first slice starts at, in degrees counterclockwise from the positive x axis, as in pyplot.

    `counterclock`
        If true, the slices follow each other counterclockwise.
    """

    total = sum(values)

    if total <= 0:
        return ()

    rv = []
    angle = -float(startangle)

    for v in values:
        sweep = 360.0 * v / total

        if counterclock:
            rv.append((angle - sweep, angle))
            angle -= sweep
        else:
            rv.append((angle, angle + sweep))
            angle += sweep

    return tuple(rv)


def find_point(center, radius, angle):
    """
    Returns the point that is `radius` from `center`, at `angle` degrees clockwise from the positive x axis.
    """

    a = math.radians(angle)
    return (center[0] + radius * math.cos(a), center[1] + radius * math.sin(a))


def layout_sector(center, inner, outer, start, end):
    """
    Returns the polygons that cover the part of a ring between the angles `start` and `end`, as a list of lists
    of points. The ring is between the radii `inner` and `outer` around `center`, and the angles are in degrees
    clockwise from the positive x axis. A part that goes more than halfway around is returned as two polygons, so
    that no polygon touches itself.
    """

    sweep = min(end - start, 360.0)

    if sweep <= 0:
        return []

    pieces = 2 if sweep > 180.0 else 1
    rv = []

    for i in range(pieces):
        a0 = start + sweep * i / pieces
        a1 = start + sweep * (i + 1) / pieces

        steps = max(2, math.ceil((a1 - a0) / 3.0))
        angles = [a0 + (a1 - a0) * j / steps for j in range(steps + 1)]

        polygon = [find_point(center, outer, a) for a in angles]
        polygon.extend(find_point(center, inner, a) for a in reversed(angles))

        rv.append(polygon)

    return rv


def layout_radar(values, lo, hi, center, radius):
    """
    Returns the points of a series of a radar plot, one for each of `values`. The first value is on the spoke
    that points up, and the others follow clockwise. A value of `lo` is at `center`, and one of `hi` is `radius`
    from it. Values outside the limits are drawn at the nearer limit.
    """

    rv = []

    for i, v in enumerate(values):
        fraction = min(max((v - lo) / (hi - lo), 0.0), 1.0)
        rv.append(find_point(center, radius * fraction, -90.0 + 360.0 * i / len(values)))

    return rv


###############################################################################
# Layout.


def compute_layout(width, height, sizes, options):
    """
    Decides where the parts of a graph go. Returns a dict with:

    "title", "xlabel", "ylabel"
        The point the text is placed at, or None if there is no such text. The title is placed by the middle of
        its top, the x label by the middle of its bottom, and the y label by its center.

    "plot"
        The (x0, y0, x1, y1) rectangle that the data is drawn in, or None if less than a pixel is left for it.

    "center", "radius"
        For a pie or radar graph, the center and radius of the circle.

    "legend"
        None, or a dict with "box", the (x, y, width, height) of the legend, and "entries", a list with the
        (swatch x, center y, text x) of each entry. There is no legend when there's no plot, or when the legend
        doesn't fit: inside the plot, or for one that's outside it, inside the graph's padding.

    `width`, `height`
        The size of the graph.

    `sizes`
        The (width, height) sizes of the graph's text: "title", "xlabel", and "ylabel" are a size or None, and
        "xticks", "yticks", "legend", and "outer" (the labels around a pie or radar graph) are lists of sizes.

    `options`
        A dict with "kind", the kind of graph; "padding", "spacing", "tick_length", "legend_padding", and
        "swatch", which are lengths in pixels; and "legend", None or a location as parse_loc returns it.
    """

    pad = options["padding"]
    spacing = options["spacing"]
    gap = spacing / 2.0

    left = pad
    top = pad
    right = width - pad
    bottom = height - pad

    rv = {"title": None, "xlabel": None, "ylabel": None, "plot": None, "center": None, "radius": 0.0, "legend": None}

    if sizes.get("title"):
        rv["title"] = (width / 2.0, top)
        top += sizes["title"][1] + spacing

    # The top of the space below the title.
    inner_top = top

    # The size of the legend, and the space it takes when it's outside the plot.
    entries = sizes.get("legend") or []
    loc = options.get("legend") if entries else None

    if loc:
        legend_pad = options["legend_padding"]
        swatch = options["swatch"]
        horizontal = loc == ("out", "bottom")

        if horizontal:
            legend_w = 2 * legend_pad + sum(swatch + gap + w for w, _h in entries) + (len(entries) - 1) * spacing * 2
            legend_h = 2 * legend_pad + max(h for _w, h in entries)
        else:
            legend_w = 2 * legend_pad + swatch + gap + max(w for w, _h in entries)
            legend_h = 2 * legend_pad + sum(h for _w, h in entries) + (len(entries) - 1) * gap

        # A legend that is wider or taller than the graph has room for, inside the padding and below the title,
        # isn't drawn, and takes no space.
        if loc[0] == "out" and (legend_w > right - left or legend_h > bottom - top):
            loc = None
        elif loc == ("out", "right"):
            right -= legend_w + spacing
        elif horizontal:
            bottom -= legend_h + spacing

    outer_right = right
    outer_bottom = bottom

    if options["kind"] in ("pie", "radar"):
        outer = sizes.get("outer") or []
        outer_w = max(w for w, _h in outer) + spacing if outer else 0.0
        outer_h = max(h for _w, h in outer) + spacing if outer else 0.0

        radius = min((right - left) / 2.0 - outer_w, (bottom - top) / 2.0 - outer_h)

        if radius >= 1:
            rv["plot"] = (left, top, right, bottom)
            rv["center"] = ((left + right) / 2.0, (top + bottom) / 2.0)
            rv["radius"] = radius

    else:
        xticks = sizes.get("xticks") or []
        yticks = sizes.get("yticks") or []
        tick_length = options["tick_length"]

        xlabel_y = None
        ylabel_x = None

        if sizes.get("xlabel"):
            xlabel_y = bottom
            bottom -= sizes["xlabel"][1] + spacing

        if sizes.get("ylabel"):
            ylabel_x = left + sizes["ylabel"][1] / 2.0
            left += sizes["ylabel"][1] + spacing

        if xticks:
            bottom -= tick_length + gap + max(h for _w, h in xticks)

            # The first and last tick labels can stick out past the ends of the axis.
            left = max(left, pad + xticks[0][0] / 2.0)
            right = min(right, outer_right - xticks[-1][0] / 2.0)

        if yticks:
            left += max(w for w, _h in yticks) + gap + tick_length
            top = max(top, (pad if rv["title"] is None else top) + max(h for _w, h in yticks) / 2.0)

        if right - left >= 1 and bottom - top >= 1:
            rv["plot"] = (left, top, right, bottom)

            if xlabel_y is not None:
                rv["xlabel"] = ((left + right) / 2.0, xlabel_y)

            if ylabel_x is not None:
                rv["ylabel"] = (ylabel_x, (top + bottom) / 2.0)

    if loc and rv["plot"] is not None:
        x0, y0, x1, y1 = rv["plot"]

        # A legend outside the plot is centered on it, but is moved to keep it inside the padding and below the
        # title.
        if loc == ("out", "right"):
            box_x = outer_right + spacing
            box_y = min(max((y0 + y1) / 2.0 - legend_h / 2.0, inner_top), height - pad - legend_h)
        elif loc == ("out", "bottom"):
            box_x = min(max((x0 + x1) / 2.0 - legend_w / 2.0, pad), width - pad - legend_w)
            box_y = outer_bottom + spacing
        else:
            free_w = x1 - x0 - 2 * spacing - legend_w
            free_h = y1 - y0 - 2 * spacing - legend_h

            # A legend that doesn't fit inside the plot isn't drawn.
            if free_w < 0 or free_h < 0:
                return rv

            box_x = x0 + spacing + free_w * loc[1]
            box_y = y0 + spacing + free_h * loc[2]

        positions = []
        x = box_x + legend_pad
        y = box_y + legend_pad

        for w, h in entries:
            if horizontal:
                positions.append((x, box_y + legend_h / 2.0, x + swatch + gap))
                x += swatch + gap + w + spacing * 2
            else:
                positions.append((x, y + h / 2.0, x + swatch + gap))
                y += h + gap

        rv["legend"] = {"box": (box_x, box_y, legend_w, legend_h), "entries": positions}

    return rv


###############################################################################
# Themes.


# The properties of a Theme, and the value each has when it isn't given.
THEME_DEFAULTS = {
    "palette": ("#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#f0e442", "#999999"),
    "background": None,
    "plot_background": None,
    "axis_color": None,
    "axis_width": 2.0,
    "spines": ("left", "bottom"),
    "grid_color": None,
    "grid_width": 1.0,
    "grid_linestyle": "-",
    "show_grid": True,
    "tick_length": 6.0,
    "max_ticks": 7,
    "linewidth": 3.0,
    "markersize": 10.0,
    "bar_outline_color": None,
    "bar_outline_width": 0.0,
    "pie_outline_color": None,
    "pie_outline_width": 2.0,
    "padding": 12.0,
    "spacing": 8.0,
    "legend_background": None,
    "legend_outline_color": None,
    "legend_padding": 8.0,
    "font": None,
    "text_color": None,
    "text_size": None,
    "title_properties": (),
    "label_properties": (),
    "tick_properties": (),
    "legend_properties": (),
    "value_properties": (),
}


def freeze_value(value):
    """
    Returns `value` with the lists in it, and in the lists and tuples in it, replaced by tuples, so that it can't
    be changed. This is used on the values of text properties, like outlines.
    """

    # In a store, list is Ren'Py's revertable list, and python_list is the list it is made from.
    if isinstance(value, (python_list, tuple)):
        return tuple(freeze_value(i) for i in value)

    return value


class Theme(python_object):
    """
    The look of a graph. A theme is given keyword arguments that replace the defaults below, and can't be changed
    once it has been created. Use `copy` to make a theme that differs from another one.

    A graph that isn't given a theme uses graph.default_theme as it is each time the graph is drawn, which a game
    can replace::

        define graph.default_theme = graph.Theme(background="#fff", text_color="#000")

    `palette`
        The colors of the series of a graph, and of the slices of a pie, when one isn't given a color. The
        colors are used in order, and repeat.

    `background`, `plot_background`
        The colors that fill the whole graph, and the area the data is drawn in. None leaves it transparent.

    `axis_color`, `axis_width`, `spines`
        The color and width of the axes and tick marks, and a tuple giving the sides of the plot that have a
        line drawn along them, from "left", "bottom", "right", and "top". An axis_color of None is the color of
        the text.

    `grid_color`, `grid_width`, `grid_linestyle`, `show_grid`
        The color, width, and line style of the grid, and if a graph has a grid when it hasn't been told. A
        grid_color of None is the color of the text, mostly transparent.

    `tick_length`, `max_ticks`
        The length of the tick marks, and the most ticks that are chosen for an axis.

    `linewidth`, `markersize`
        The width of lines and the size of markers that aren't given one.

    `bar_outline_color`, `bar_outline_width`, `pie_outline_color`, `pie_outline_width`
        The color and width of the line around each bar and each slice of a pie. No line is drawn when the
        color is None or the width is 0.

    `padding`, `spacing`
        The space between the edge of the graph and what's in it, and between the parts of the graph.

    `legend_background`, `legend_outline_color`, `legend_padding`
        The colors that fill and outline the legend, each of which may be None, and the space inside it.

    `font`, `text_color`, `text_size`
        The font, color, and size of the text of a graph. Each defaults to None, which takes it from
        style.default, so that graphs match the game they're in.

    `title_properties`, `label_properties`, `tick_properties`, `legend_properties`, `value_properties`
        Dicts of text style properties for the title, the axis labels, the tick labels and the labels around pie
        and radar graphs, the legend, and the values written on pie slices. These are applied over the font,
        color, and size above. Unless a dict has a size, the title is text_size, the axis labels 0.8 times that,
        and the others 0.7 times it.
    """

    def __init__(self, **kwargs):
        values = dict(THEME_DEFAULTS)

        for k, v in kwargs.items():
            if k not in values:
                raise TypeError(f"{k!r} is not a property of a graph.Theme.")

            values[k] = v

        for k, v in values.items():
            if k == "palette":
                v = tuple(Color(i) for i in v)

                if not v:
                    raise ValueError("The palette of a graph.Theme needs at least one color.")

            elif k == "spines":
                v = tuple(v)

                if not all(i in ("left", "bottom", "right", "top") for i in v):
                    raise ValueError(
                        f"The spines of a graph.Theme are 'left', 'bottom', 'right', and 'top', not {v!r}."
                    )

            elif k == "grid_linestyle":
                convert_linestyle(v)

                if not isinstance(v, str):
                    v = tuple(v)

            elif k.endswith("_properties"):
                v = tuple((name, freeze_value(value)) for name, value in dict(v).items())

            elif k.endswith(("color", "background")):
                v = convert_color(v)

            elif k == "font":
                if v is not None and not isinstance(v, str):
                    raise ValueError(f"The font of a graph.Theme must be a string or None, not {v!r}.")

            elif k == "show_grid":
                v = bool(v)

            elif not (k == "text_size" and v is None):
                # Everything else is a length or a count.
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= LARGEST:
                    raise ValueError(f"The {k} of a graph.Theme must be a number that is 0 or more, not {v!r}.")

                if k == "text_size" and v == 0:
                    raise ValueError("The text_size of a graph.Theme must be more than 0.")

            self.__dict__[k] = v

    def __setattr__(self, name, value):
        raise AttributeError("A graph.Theme can't be changed. Use its copy method to make a changed copy.")

    def __delattr__(self, name):
        raise AttributeError("A graph.Theme can't be changed. Use its copy method to make a changed copy.")

    def __setstate__(self, state):
        # A theme saved by an older version of this file gets the defaults of the properties added since.
        self.__dict__.update(Theme().__dict__)
        self.__dict__.update(state)

    def copy(self, **changes):
        """
        Returns a new theme that is the same as this one, apart from the properties given as keyword arguments.
        """

        values = {k: self.__dict__[k] for k in THEME_DEFAULTS}
        values.update(changes)

        return Theme(**values)

    def get_text_properties(self, role, defaults):
        """
        Returns a new dict of the properties of text with `role`, one of the keys of TEXT_ROLES.

        `defaults`
            The (font, size, color) of text when the theme doesn't give them.
        """

        font, size, color = defaults[:3]

        rv = {
            "font": self.font or font,
            "size": max(1, round((self.text_size or size) * TEXT_ROLES[role])),
            "color": self.text_color or color,
            "substitute": False,
        }

        rv.update(dict(self.__dict__[role + "_properties"]))

        return rv


default_theme = Theme()


###############################################################################
# Planning what to draw.


def freeze(**kwargs):
    """
    Returns the keyword arguments as a tuple of (name, value) pairs. This is how a Graph keeps each of its series,
    as a tuple can't be changed, and so is only rolled back along with the graph that has it.
    """

    return tuple(kwargs.items())


def find_kind(series):
    """
    Returns the kind of graph that has `series`, a sequence of frozen series: "cartesian", "pie", "radar", or None
    if there are no series.
    """

    for s in series:
        kind = dict(s)["type"]
        return kind if kind in ("pie", "radar") else "cartesian"

    return None


def find_axis_kind(series, axis):
    """
    Returns the kind of the values on `axis`, "x" or "y", of the frozen series in `series`, or None if none of
    them has a value there.
    """

    for s in series:
        kind = dict(s).get(axis + "kind")

        if kind is not None:
            return kind

    return None


def fade(color, alpha):
    """
    Returns `color` with its opacity multiplied by `alpha`.
    """

    return Color(color).opacity(alpha)


def text_op(text, pos, anchor, properties, rotate=0.0):
    """
    Returns the operation that draws `text` with `anchor` at `pos`, with the text properties `properties`.
    """

    kwargs = dict(properties)
    kwargs["anchor"] = anchor

    if rotate:
        kwargs["rotate"] = rotate

    return ("text", (text, pos), kwargs)


def line_ops(points, width, color, pattern, closed=False):
    """
    Returns the operations that draw a line through `points`, a list of two or more points, with the dash pattern
    `pattern`, or solid if it's None.
    """

    if pattern is None:
        return [
            (
                "polyline",
                (points,),
                {"width": width, "join": "round", "cap": "round", "closed": closed, "a_color": color},
            )
        ]

    if closed:
        points = list(points) + [points[0]]

    return [
        ("polyline", (dash,), {"width": width, "join": "round", "cap": "butt", "a_color": color})
        for dash in split_dashes(points, pattern)
    ]


def resolve_cartesian(state, theme):
    """
    Works out the axes of a graph with x and y axes. Returns a dict with "series", a list of dicts, one for each
    series, to which "px" and "py", the positions of its values along the axes, and "color" have been added;
    "rects", the bars as layout_bars returns them, indexed into "bars", the list of series that are bars; and "x"
    and "y", each a dict with the "kind", "categories", "lo", "hi", and "ticks" of that axis. build_graph adds
    "sizes", the sizes of the labels of the ticks.
    """

    series = [dict(s) for s in state["series"]]
    rv = {"series": series, "x": {}, "y": {}}

    for i, s in enumerate(series):
        if s["color"] is None:
            s["color"] = theme.palette[i % len(theme.palette)]

    for axis in ("x", "y"):
        kind = find_axis_kind(state["series"], axis) or "number"
        categories = []

        if kind == "label":
            for s in series:
                for v in s[axis]:
                    if v is not None and v not in categories:
                        categories.append(v)

        for s in series:
            if kind == "label":
                s["p" + axis] = [None if v is None else float(categories.index(v)) for v in s[axis]]
            else:
                s["p" + axis] = list(s[axis])

        rv[axis] = {"kind": kind, "categories": categories}

    bars = [s for s in series if s["type"] == "bar"]
    bar_data = [(s["px"], s["py"], s["width"], s["stack"]) for s in bars]

    # Strings are one apart along an axis, whichever of them have bars.
    if rv["x"]["kind"] == "label":
        step = 1.0
    else:
        step = find_bar_step(bar_data, DAY if rv["x"]["kind"] == "time" else 1.0)

    rv["bars"] = bars
    rv["rects"] = layout_bars(bar_data, step)

    # The extent of the data. A point counts only when it has both coordinates.
    xs = []
    ys = []

    for s in series:
        if s["type"] == "bar":
            continue

        for x, y in zip(s["px"], s["py"]):
            if x is not None and y is not None:
                xs.append(x)
                ys.append(y)

    # Each bar has the whole of its step along the x axis, so that the first and last have space around them.
    for s in bars:
        for x, y in zip(s["px"], s["py"]):
            if y is not None:
                xs.extend((x - step / 2.0, x + step / 2.0))

    for _i, _x0, _x1, y0, y1 in rv["rects"]:
        ys.extend((y0, y1))

    for axis, values, user, spec in (
        ("x", xs, state["xlim"], state["xticks"]),
        ("y", ys, state["ylim"], state["yticks"]),
    ):
        a = rv[axis]

        if a["kind"] == "label":
            lo = 0.0 if a["categories"] else None
            hi = len(a["categories"]) - 1.0 if a["categories"] else None
        else:
            lo = min(values) if values else None
            hi = max(values) if values else None

        a["lo"], a["hi"] = find_limits(
            lo,
            hi,
            a["kind"],
            user[0],
            user[1],
            include_zero=(axis == "y" and bool(bars)),
            nice=not (axis == "x" and bars),
            max_ticks=theme.max_ticks,
        )

        a["ticks"] = resolve_ticks(a["kind"], a["lo"], a["hi"], a["categories"], spec, theme.max_ticks)

    return rv


def find_legend_entries(state, theme):
    """
    Returns the entries of the legend of a graph, as a list of dicts, each with a "label" and what's needed to
    draw its swatch: a "type", a "color", and for lines, the "linewidth", "linestyle", "marker", and "markersize".
    """

    rv = []

    for i, frozen in enumerate(state["series"]):
        s = dict(frozen)

        if s["type"] == "pie":
            for j, label in enumerate(s["labels"] or ()):
                if label is not None:
                    rv.append({"label": label, "type": "pie", "color": find_slice_color(s, j, theme)})

        elif s["label"] is not None:
            entry = dict(s)
            entry["color"] = s["color"] or theme.palette[i % len(theme.palette)]
            rv.append(entry)

    return rv


def find_slice_color(pie, index, theme):
    """
    Returns the color of slice `index` of the pie series `pie`.
    """

    colors = pie["colors"] or theme.palette
    return colors[index % len(colors)]


def plan_legend(entries, layout, theme, properties):
    """
    Returns the operations that draw the legend, with `entries` as find_legend_entries returns them and `layout`
    the "legend" of the layout.
    """

    ops = []
    texts = []

    if theme.legend_background is not None:
        ops.append(("rect", layout["box"], {"a_color": theme.legend_background}))

    if theme.legend_outline_color is not None:
        ops.append(("rect", layout["box"], {"fill": False, "width": 1.0, "a_color": theme.legend_outline_color}))

    swatch = properties["swatch"]

    for entry, (x, y, text_x) in zip(entries, layout["entries"]):
        color = entry["color"]

        if entry["type"] in ("line", "radar"):
            width = entry["linewidth"] if entry["linewidth"] is not None else theme.linewidth
            pattern = scale_pattern(entry["linestyle"], width)

            ops.extend(line_ops([(x, y), (x + swatch, y)], width, color, pattern))

            if entry["marker"]:
                size = entry["markersize"] if entry["markersize"] is not None else theme.markersize

                if size > 0:
                    ops.append(("stamp", ((entry["marker"], size), [(x + swatch / 2.0, y)]), {"a_color": color}))

        elif entry["type"] == "scatter" and theme.markersize > 0:
            ops.append(("stamp", ((entry["marker"], theme.markersize), [(x + swatch / 2.0, y)]), {"a_color": color}))

        else:
            side = swatch * 0.6
            ops.append(("rect", (x + (swatch - side) / 2.0, y - side / 2.0, side, side), {"a_color": color}))

        texts.append(text_op(entry["label"], (text_x, y), (0.0, 0.5), properties["legend"]))

    return ops + texts


def plan_cartesian(state, axes, layout, theme, properties):
    """
    Returns the operations that draw the data, axes, and labels of a graph with x and y axes.
    """

    ops = []
    texts = []

    rect = layout["plot"]
    x0, y0, x1, y1 = rect
    xa = axes["x"]
    ya = axes["y"]

    def mapx(v):
        return map_value(v, xa["lo"], xa["hi"], x0, x1)

    def mapy(v):
        return map_value(v, ya["lo"], ya["hi"], y1, y0)

    text_color = properties["tick"]["color"]
    axis_color = theme.axis_color if theme.axis_color is not None else text_color
    grid_color = theme.grid_color if theme.grid_color is not None else fade(text_color, 0.2)

    if theme.plot_background is not None:
        ops.append(("rect", (x0, y0, x1 - x0, y1 - y0), {"a_color": theme.plot_background}))

    # The grid.
    show, which = state["grid"]

    if show is None:
        show = theme.show_grid

    if show and theme.grid_width > 0:
        pattern = scale_pattern(convert_linestyle(theme.grid_linestyle), theme.grid_width)

        if which in ("both", "x"):
            for v, _label in xa["ticks"]:
                ops.extend(line_ops([(mapx(v), y0), (mapx(v), y1)], theme.grid_width, grid_color, pattern))

        if which in ("both", "y"):
            for v, _label in ya["ticks"]:
                ops.extend(line_ops([(x0, mapy(v)), (x1, mapy(v))], theme.grid_width, grid_color, pattern))

    # The points of each series, with None where a value is missing.
    for s in axes["series"]:
        s["points"] = [None if (x is None or y is None) else (mapx(x), mapy(y)) for x, y in zip(s["px"], s["py"])]

    # The areas under lines.
    baseline = mapy(min(max(0.0, ya["lo"]), ya["hi"]))

    for s in axes["series"]:
        if s["type"] == "line" and s["fill"]:
            triangles = layout_fill(s["points"], baseline, rect)

            if triangles:
                ops.append(("triangles", (triangles,), {"a_color": fade(s["color"], s["fill"])}))

    # The bars.
    for i, bx0, bx1, by0, by1 in axes["rects"]:
        clamped = clamp_rect(mapx(bx0), mapy(by0), mapx(bx1), mapy(by1), rect)

        if clamped is None:
            continue

        ops.append(("rect", clamped, {"a_color": axes["bars"][i]["color"]}))

        if theme.bar_outline_color is not None and theme.bar_outline_width > 0:
            ops.append((
                "rect",
                clamped,
                {"fill": False, "width": theme.bar_outline_width, "a_color": theme.bar_outline_color},
            ))

    # The lines.
    for s in axes["series"]:
        if s["type"] != "line":
            continue

        width = s["linewidth"] if s["linewidth"] is not None else theme.linewidth

        if width <= 0:
            continue

        pattern = scale_pattern(s["linestyle"], width)

        for run in clip_polyline(s["points"], rect):
            ops.extend(line_ops(run, width, s["color"], pattern))

    # The markers, in one stamp for each size.
    for s in axes["series"]:
        if s["type"] not in ("line", "scatter") or not s["marker"]:
            continue

        groups = {}

        for i, p in enumerate(s["points"]):
            # A point on a limit can be placed a tiny fraction of a pixel past it, and is still drawn.
            if p is None or not (x0 - 0.01 <= p[0] <= x1 + 0.01 and y0 - 0.01 <= p[1] <= y1 + 0.01):
                continue

            if s["type"] == "scatter" and s["sizes"] is not None:
                size = s["sizes"][i]
            elif s["markersize"] is not None:
                size = s["markersize"]
            else:
                size = theme.markersize

            if size > 0:
                groups.setdefault(size, []).append(p)

        for size, points in groups.items():
            ops.append(("stamp", ((s["marker"], size), points), {"a_color": s["color"]}))

    # The axes, and the ticks.
    sides = {
        "left": ((x0, y0), (x0, y1)),
        "bottom": ((x0, y1), (x1, y1)),
        "right": ((x1, y0), (x1, y1)),
        "top": ((x0, y0), (x1, y0)),
    }
    gap = theme.spacing / 2.0

    if theme.axis_width > 0:
        for side in theme.spines:
            ops.append((
                "polyline",
                (list(sides[side]),),
                {"width": theme.axis_width, "cap": "square", "a_color": axis_color},
            ))

    # Every tick has a mark, but a label is only drawn where there's room for it.
    shown = thin_labels([mapx(v) for v, _label in xa["ticks"]], [w for w, _h in xa["sizes"]], gap)

    for i, (v, label) in enumerate(xa["ticks"]):
        x = mapx(v)

        if theme.axis_width > 0 and theme.tick_length > 0:
            ops.append((
                "polyline",
                ([(x, y1), (x, y1 + theme.tick_length)],),
                {"width": theme.axis_width, "a_color": axis_color},
            ))

        if i in shown:
            texts.append(text_op(label, (x, y1 + theme.tick_length + gap), (0.5, 0.0), properties["tick"]))

    shown = thin_labels([mapy(v) for v, _label in ya["ticks"]], [h for _w, h in ya["sizes"]], 0.0)

    for i, (v, label) in enumerate(ya["ticks"]):
        y = mapy(v)

        if theme.axis_width > 0 and theme.tick_length > 0:
            ops.append((
                "polyline",
                ([(x0 - theme.tick_length, y), (x0, y)],),
                {"width": theme.axis_width, "a_color": axis_color},
            ))

        if i in shown:
            texts.append(text_op(label, (x0 - theme.tick_length - gap, y), (1.0, 0.5), properties["tick"]))

    if layout["xlabel"] is not None:
        texts.append(text_op(state["xlabel"], layout["xlabel"], (0.5, 1.0), properties["label"]))

    if layout["ylabel"] is not None:
        texts.append(text_op(state["ylabel"], layout["ylabel"], (0.5, 0.5), properties["label"], rotate=-90.0))

    return ops, texts


def find_outer_anchor(angle):
    """
    Returns the anchor of a label that is outside a circle, at `angle` degrees clockwise from the positive x
    axis, so that the label is beside the circle and doesn't overlap it.
    """

    a = math.radians(angle)
    return (0.5 - 0.5 * math.cos(a), 0.5 - 0.5 * math.sin(a))


def plan_pie(state, layout, theme, properties, outer_labels):
    """
    Returns the operations that draw a pie chart.

    `outer_labels`
        If true, the labels of the slices are drawn around the pie.
    """

    ops = []
    texts = []

    pie = dict(state["series"][0])
    values = pie["values"]
    explode = pie["explode"]

    slices = layout_pie(values, pie["startangle"], pie["counterclock"])
    total = sum(values)

    center = layout["center"]
    radius = layout["radius"] / (1.0 + max(explode))
    inner = radius * pie["hole"]

    outline = theme.pie_outline_color is not None and theme.pie_outline_width > 0
    outline_kwargs = {"width": theme.pie_outline_width, "join": "round", "a_color": theme.pie_outline_color}

    for i, (start, end) in enumerate(slices):
        if end - start <= 0:
            continue

        middle = (start + end) / 2.0
        c = find_point(center, radius * explode[i], middle)
        color = find_slice_color(pie, i, theme)
        whole = end - start >= 360.0

        if inner > 0:
            for polygon in layout_sector(c, inner, radius, start, end):
                ops.append(("polygon", (polygon,), {"a_color": color}))

            if outline:
                for r in (inner, radius):
                    ops.append(("arc", (c, r, r, start, end), dict(outline_kwargs)))

                if not whole:
                    for a in (start, end):
                        ops.append((
                            "polyline",
                            ([find_point(c, inner, a), find_point(c, radius, a)],),
                            dict(outline_kwargs, cap="round"),
                        ))

        else:
            ops.append(("arc", (c, radius, radius, start, end), {"fill": True, "close": "pie", "a_color": color}))

            if outline:
                ops.append((
                    "arc",
                    (c, radius, radius, start, end),
                    dict(outline_kwargs, close="open" if whole else "pie"),
                ))

        if pie["fmt"] is not None:
            where = (inner + radius) / 2.0 if inner > 0 else radius * 0.6
            text = pie["fmt"].format(100.0 * values[i] / total)
            texts.append(text_op(text, find_point(c, where, middle), (0.5, 0.5), properties["value"]))

        if outer_labels and pie["labels"] is not None and pie["labels"][i] is not None:
            pos = find_point(c, radius + theme.spacing / 2.0, middle)
            texts.append(text_op(pie["labels"][i], pos, find_outer_anchor(middle), properties["tick"]))

    return ops, texts


def resolve_radar(state, theme):
    """
    Works out the radial axis of a radar plot. Returns a dict with "series", a list of dicts, one for each
    series, with its color filled in; "labels", the labels of the spokes; and the "lo", "hi", and "ticks" of the
    radial axis.
    """

    series = [dict(s) for s in state["series"]]

    for i, s in enumerate(series):
        if s["color"] is None:
            s["color"] = theme.palette[i % len(theme.palette)]

    values = [v for s in series for v in s["values"]]

    lo, hi = find_limits(
        min(values) if values else None,
        max(values) if values else None,
        "number",
        state["ylim"][0],
        state["ylim"][1],
        include_zero=True,
        max_ticks=theme.max_ticks,
    )

    ticks = resolve_ticks("number", lo, hi, [], state["yticks"], theme.max_ticks)

    return {"series": series, "labels": series[0]["labels"], "lo": lo, "hi": hi, "ticks": ticks}


def plan_radar(state, axes, layout, theme, properties):
    """
    Returns the operations that draw a radar plot.
    """

    ops = []
    texts = []

    center = layout["center"]
    radius = layout["radius"]
    lo = axes["lo"]
    hi = axes["hi"]
    count = len(axes["labels"])

    text_color = properties["tick"]["color"]
    axis_color = theme.axis_color if theme.axis_color is not None else text_color
    grid_color = theme.grid_color if theme.grid_color is not None else fade(text_color, 0.2)

    show = state["grid"][0]

    if show is None:
        show = theme.show_grid

    # The rings and spokes.
    if show and theme.grid_width > 0:
        pattern = scale_pattern(convert_linestyle(theme.grid_linestyle), theme.grid_width)

        for v, _label in axes["ticks"]:
            if lo < v < hi:
                ring = layout_radar([v] * count, lo, hi, center, radius)
                ops.extend(line_ops(ring, theme.grid_width, grid_color, pattern, closed=True))

        for p in layout_radar([hi] * count, lo, hi, center, radius):
            ops.extend(line_ops([center, p], theme.grid_width, grid_color, pattern))

    if theme.axis_width > 0:
        ring = layout_radar([hi] * count, lo, hi, center, radius)
        ops.append((
            "polyline",
            (ring,),
            {"width": theme.axis_width, "join": "round", "closed": True, "a_color": axis_color},
        ))

    for v, label in axes["ticks"]:
        if v > lo:
            x, y = layout_radar([v], lo, hi, center, radius)[0]
            texts.append(text_op(label, (x - theme.spacing / 2.0, y), (1.0, 0.0), properties["tick"]))

    for i, label in enumerate(axes["labels"]):
        angle = -90.0 + 360.0 * i / count
        pos = find_point(center, radius + theme.spacing / 2.0, angle)
        texts.append(text_op(label, pos, find_outer_anchor(angle), properties["tick"]))

    # The series.
    for s in axes["series"]:
        points = layout_radar(s["values"], lo, hi, center, radius)
        width = s["linewidth"] if s["linewidth"] is not None else theme.linewidth

        # A polygon needs some area for Canvas to fill it.
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))

        if s["fill"] and abs(area) > 1e-6:
            ops.append(("polygon", (points,), {"a_color": fade(s["color"], s["fill"])}))

        if width > 0:
            ops.extend(line_ops(points, width, s["color"], scale_pattern(s["linestyle"], width), closed=True))

        if s["marker"]:
            size = s["markersize"] if s["markersize"] is not None else theme.markersize

            if size > 0:
                ops.append(("stamp", ((s["marker"], size), points), {"a_color": s["color"]}))

    return ops, texts


def find_geometry(axes, layout):
    """
    Returns what locate needs to know of a graph with x and y axes: a (rect, x, y, lines) tuple, where rect is the
    rectangle of the plot, x and y are each the (kind, lo, hi, categories) of an axis, and lines has an (index,
    label, color, px, py) tuple for each line, with the number of the series among those of the graph and the
    positions of its points along the axes. Returns None if there is no plot or no line.

    `axes`
        The axes of the graph, as resolve_cartesian returns them.

    `layout`
        The layout of the graph, as compute_layout returns it.
    """

    lines = tuple(
        (i, s["label"], s["color"], tuple(s["px"]), tuple(s["py"]))
        for i, s in enumerate(axes["series"])
        if s["type"] == "line"
    )

    if layout["plot"] is None or not lines:
        return None

    x, y = (((a["kind"], a["lo"], a["hi"], tuple(a["categories"]))) for a in (axes["x"], axes["y"]))

    return (tuple(layout["plot"]), x, y, lines)


def build_plan(state, theme, width, height, measure, defaults):
    """
    Returns everything that is drawn for a graph: the plan that build_graph returns, without the geometry. The
    arguments are those of build_graph.
    """

    return build_graph(state, theme, width, height, measure, defaults)[0]


def build_graph(state, theme, width, height, measure, defaults):
    """
    Returns a (plan, geometry) tuple. The plan is everything that is drawn for a graph, as a tuple of operations.
    Each operation is a (name, args, kwargs) tuple, where name is the name of the Canvas method that draws it, apart
    from "stamp", where the first argument is the (shape, size) of a marker, where Canvas.stamp takes a canvas. The
    geometry is where the lines of the graph are, as find_geometry returns it, or None if the graph has none.

    `state`
        A dict describing the graph, as Graph.get_state returns it.

    `theme`
        The Theme the graph is drawn with.

    `width`, `height`
        The size of the graph.

    `measure`
        A function that is called with a string and a dict of text properties, and returns the (width, height) of
        that text.

    `defaults`
        The (font, size, color) of text, where the theme doesn't give them.
    """

    properties = {role: theme.get_text_properties(role, defaults) for role in TEXT_ROLES}
    properties["swatch"] = properties["legend"]["size"] * 1.6

    kind = find_kind(state["series"]) or "cartesian"

    ops = []
    texts = []

    if theme.background is not None:
        ops.append(("rect", (0, 0, width, height), {"a_color": theme.background}))

    loc, show = state["legend"]
    entries = find_legend_entries(state, theme) if show else []

    sizes = {"legend": [measure(e["label"], properties["legend"]) for e in entries]}

    for name, role in (("title", "title"), ("xlabel", "label"), ("ylabel", "label")):
        if state[name] and (name == "title" or kind == "cartesian"):
            sizes[name] = measure(state[name], properties[role])

    if kind == "cartesian":
        axes = resolve_cartesian(state, theme)
        sizes["xticks"] = axes["x"]["sizes"] = [measure(label, properties["tick"]) for _v, label in axes["x"]["ticks"]]
        sizes["yticks"] = axes["y"]["sizes"] = [measure(label, properties["tick"]) for _v, label in axes["y"]["ticks"]]

    elif kind == "radar":
        axes = resolve_radar(state, theme)
        sizes["outer"] = [measure(label, properties["tick"]) for label in axes["labels"]]

    else:
        axes = None
        labels = dict(state["series"][0])["labels"]

        if labels is not None and not entries:
            sizes["outer"] = [measure(label, properties["tick"]) for label in labels if label is not None]

    layout = compute_layout(
        width,
        height,
        sizes,
        {
            "kind": kind,
            "padding": theme.padding,
            "spacing": theme.spacing,
            "tick_length": theme.tick_length,
            "legend_padding": theme.legend_padding,
            "swatch": properties["swatch"],
            "legend": loc,
        },
    )

    if layout["title"] is not None:
        texts.append(text_op(state["title"], layout["title"], (0.5, 0.0), properties["title"]))

    if layout["plot"] is not None:
        if kind == "cartesian":
            more = plan_cartesian(state, axes, layout, theme, properties)
        elif kind == "radar":
            more = plan_radar(state, axes, layout, theme, properties)
        else:
            more = plan_pie(state, layout, theme, properties, not entries)

        ops.extend(more[0])
        texts.extend(more[1])

        if layout["legend"] is not None:
            ops.extend(plan_legend(entries, layout["legend"], theme, properties))

    geometry = find_geometry(axes, layout) if kind == "cartesian" else None

    # Canvas draws text over every shape, so this order is the order things are drawn in.
    plan = tuple(i for i in ops + texts if i[0] != "text") + tuple(i for i in ops + texts if i[0] == "text")

    return plan, geometry


###############################################################################
# Drawing.


def make_marker(shape, size):
    """
    Returns a Canvas with the marker `shape`, one of MARKERS, drawn `size` pixels across around its origin, for
    Canvas.stamp to copy.
    """

    r = size / 2.0
    c = Canvas((max(size, 1.0), max(size, 1.0)))

    if shape == "o":
        c.circle((0, 0), r)

    elif shape == "s":
        c.rect(-r * 0.85, -r * 0.85, r * 1.7, r * 1.7)

    elif shape == "^":
        c.polygon([(0, -r), (r, r * 0.8), (-r, r * 0.8)])

    elif shape == "v":
        c.polygon([(0, r), (-r, -r * 0.8), (r, -r * 0.8)])

    elif shape == "D":
        c.polygon([(0, -r), (r, 0), (0, r), (-r, 0)])

    elif shape == "x":
        d = r * 0.8
        c.line((-d, -d), (d, d), width=size / 4.0, cap="round")
        c.line((-d, d), (d, -d), width=size / 4.0, cap="round")

    elif shape == "+":
        c.line((-r, 0), (r, 0), width=size / 4.0, cap="round")
        c.line((0, -r), (0, r), width=size / 4.0, cap="round")

    else:
        points = []

        for i in range(10):
            points.append(find_point((0, 0), r * 1.15 if i % 2 == 0 else r * 0.5, -90.0 + 36.0 * i))

        c.polygon(points)

    return c


def draw_plan(canvas, plan):
    """
    Draws `plan`, a tuple of operations that build_plan returned, on `canvas`.
    """

    markers = {}

    for name, args, kwargs in plan:
        if name == "stamp":
            key, points = args

            if key not in markers:
                markers[key] = make_marker(*key)

            canvas.stamp(markers[key], points, **kwargs)

        else:
            getattr(canvas, name)(*args, **kwargs)


def measure_text(text, properties, width, height):
    """
    Returns the (width, height) of `text` when it's drawn with the text properties `properties` on a canvas of
    the given size.
    """

    w, h = Text(text, **properties).size(width, height)
    return (float(w), float(h))


###############################################################################
# The mouse.


class LineLocation(python_object):
    """
    Where one line of a graph is, at the mouse. The fields are:

    `index`
        The number of the line among the series of the graph, in the order they were added, from 0.

    `label`, `color`
        The label the line was given, which may be None, and the Color it's drawn in.

    `point`
        The number, among the values given to plot, of the point of the line that is nearest the mouse along the x
        axis, of those that have a y value. Of two that are as near, it's the first. This is None when the line
        has no points, as are the fields below.

    `x`, `y`
        The values of that point: a float, a datetime.datetime, or a string, as each axis has. A time is a
        datetime without a time zone, whatever was plotted: a date is the midnight that begins it, and a datetime
        that had a time zone is in UTC. One is None for a time that a datetime can't hold.

    `pos`
        The (x, y) position of that point, in pixels from the top left of the graph. A point that's outside the
        limits of the graph is outside the plot.

    `interpolated`
        The y value of the line at the mouse, on the first of the line's segments that passes the mouse's x. This
        is None when no segment does, as it is past the ends of the line and in a gap, and when the y axis has
        strings. When the mouse is exactly at one of the two points of that segment, this is that point's y value,
        unless the y axis has strings, and `interpolated_pos` is its position; for a segment straight up, they are
        the first point's.

    `interpolated_pos`
        The (x, y) position of the line at the mouse, in pixels from the top left of the graph, or None when no
        segment passes the mouse's x.
    """

    def __init__(
        self, index, label, color, point=None, x=None, y=None, pos=None, interpolated=None, interpolated_pos=None
    ):
        self.index = index
        self.label = label
        self.color = color
        self.point = point
        self.x = x
        self.y = y
        self.pos = pos
        self.interpolated = interpolated
        self.interpolated_pos = interpolated_pos


class Location(python_object):
    """
    Where the mouse is over the plot of a line graph, as it's given to the callbacks of Graph.on_hover and
    Graph.on_click. The fields are:

    `pos`
        The (x, y) position of the mouse, in pixels from the top left of the graph.

    `x`, `y`
        The values at the mouse along each axis: a float, a datetime.datetime, or the nearest of the strings of an
        axis of strings. A time is a datetime without a time zone, in UTC if the times plotted had time zones. One
        is None for a time that a datetime can't hold.

    `lines`
        A tuple with a LineLocation for each line of the graph, in the order they were added.
    """

    def __init__(self, pos, x, y, lines):
        self.pos = pos
        self.x = x
        self.y = y
        self.lines = lines


def interpolate_segment(a, b, x, xaxis, yaxis, rect):
    """
    Returns the (position along y, y pixel) of the segment of a line from `a` to `b`, where the mouse is `x` pixels
    from the left of the graph. `a` and `b` are points as locate_line has them: (number, position along x, position
    along y, x pixel, y pixel). `x` must be between their x pixels, or at one. `xaxis`, `yaxis`, and `rect` are the
    axes and the plot of a geometry.

    At a point, the result is that point's own position and pixel, and for a segment straight up it's those of
    `a`. Between the points, it's worked out exactly, with fractions, from the positions rather than the pixels of
    the points, so it's on the line through the data however far away the points are. It is never outside what
    the two points have.
    """

    if x == a[3]:
        return a[2], a[4]

    if x == b[3]:
        return b[2], b[4]

    xlo, xhi = Fraction(xaxis[1]), Fraction(xaxis[2])
    ylo, yhi = Fraction(yaxis[1]), Fraction(yaxis[2])
    x0, y0, x1, y1 = (Fraction(i) for i in rect)
    ax, ay, bx, by = (Fraction(i) for i in (a[1], a[2], b[1], b[2]))

    # The x pixels of the points differ here, so their positions along x do, and the plot has a width.
    at = xlo + (Fraction(x) - x0) / (x1 - x0) * (xhi - xlo)

    # The pixels of the points are rounded, which can leave the mouse a little past one of them.
    t = min(max((at - ax) / (bx - ax), 0), 1)

    value = ay + t * (by - ay)
    pixel = y1 + (value - ylo) / (yhi - ylo) * (y0 - y1)

    # A pixel beyond what a float can hold is outside anything that is drawn.
    pixel = float(max(min(pixel, LARGEST_FLOAT), -LARGEST_FLOAT))

    return float(value), min(max(pixel, min(a[4], b[4])), max(a[4], b[4]))


def locate_line(line, x, xaxis, yaxis, rect):
    """
    Returns the LineLocation of `line`, one of the lines of a geometry, when the mouse is `x` pixels from the left
    of the graph. `xaxis`, `yaxis`, and `rect` are the axes and the plot of that geometry.
    """

    index, label, color, px, py = line
    xkind, xlo, xhi, xcategories = xaxis
    ykind, ylo, yhi, ycategories = yaxis
    x0, y0, x1, y1 = rect

    rv = LineLocation(index, label, color)

    # The points that have a position, as (number, position along x, position along y, x pixel, y pixel).
    points = [
        (i, vx, vy, map_value(vx, xlo, xhi, x0, x1), map_value(vy, ylo, yhi, y1, y0))
        for i, (vx, vy) in enumerate(zip(px, py))
        if vx is not None and vy is not None
    ]

    if not points:
        return rv

    # min returns the first of the points that are as near.
    i, vx, vy, sx, sy = min(points, key=lambda p: abs(p[3] - x))

    rv.point = i
    rv.x = restore_value(vx, xkind, xcategories)
    rv.y = restore_value(vy, ykind, ycategories)
    rv.pos = (sx, sy)

    for a, b in pairwise(points):
        # A segment is between points that are next to each other in the values, with none missing between.
        if b[0] != a[0] + 1 or not (min(a[3], b[3]) <= x <= max(a[3], b[3])):
            continue

        value, pixel = interpolate_segment(a, b, x, xaxis, yaxis, rect)
        rv.interpolated_pos = (x, pixel)

        if ykind != "label":
            rv.interpolated = restore_value(value, ykind, ycategories)

        break

    return rv


def locate(geometry, x, y):
    """
    Returns the Location of the point (`x`, `y`), in pixels from the top left of a graph, or None if it isn't in
    the plot of a graph that has lines.

    `geometry`
        Where the lines of the graph are, as build_graph returns it, which may be None.
    """

    if geometry is None:
        return None

    rect, xaxis, yaxis, lines = geometry
    x0, y0, x1, y1 = rect

    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return None

    return Location(
        (x, y),
        restore_value(unmap_value(x, xaxis[1], xaxis[2], x0, x1), xaxis[0], xaxis[3]),
        restore_value(unmap_value(y, yaxis[1], yaxis[2], y1, y0), yaxis[0], yaxis[3]),
        tuple(locate_line(line, x, xaxis, yaxis, rect) for line in lines),
    )


def decide_event(what, drawn, inside, hovering, pressed, has_hover, has_click):
    """
    Decides what a graph does about a mouse event. Returns an (action, hovering, pressed) tuple, where action is
    "hover" to call the hover callback with the location, "leave" to call it with None, "click" to call the click
    callback, or None to do nothing, and the other two are the new values of `hovering` and `pressed`.

    `what`
        "motion" when the mouse has moved, "down" when its button has been pressed, "up" when released, and
        "cancel" when the button has been pressed or released in a way that isn't part of a click, as it is with
        the control key held.

    `drawn`
        True if the graph has been drawn since it last changed. Until it has, there's nothing to find the mouse
        in, and so no telling if it has left the plot.

    `inside`
        True if the mouse is in the plot of a graph that has lines.

    `hovering`
        True if the hover callback was last called with a location.

    `pressed`
        True if the button was pressed in the plot, and hasn't been released.

    `has_hover`, `has_click`
        True if the graph has each of the callbacks.
    """

    if what == "up" and drawn and pressed and inside and has_click:
        return "click", hovering, False

    # Any other release ends a press, and a new press replaces one, wherever it is.
    if what in ("up", "cancel"):
        return None, hovering, False

    if what == "down":
        return None, hovering, bool(drawn and inside and has_click)

    if not drawn:
        return None, hovering, pressed

    if what == "motion" and has_hover:
        if inside:
            return "hover", True, pressed

        if hovering:
            return "leave", False, pressed

    return None, hovering, pressed


###############################################################################
# The displayable.


class Cache(python_object):
    """
    Holds the Canvas a Graph was last drawn with, and what the mouse is doing over it. This is its own object, and
    not a field of the Graph, because it isn't part of what the graph is: it is not rolled back, as this class isn't
    revertable, and it is saved and loaded as an empty Cache.
    """

    def __init__(self):
        # None, or a (key, canvas, geometry) tuple with the size the graph was drawn at followed by what
        # Graph.get_key returned then, the Canvas, and where the lines are, as build_graph returns it. This is only
        # set once the canvas has been rendered.
        self.built = None

        # True if the hover callback of the graph was last called with a location. This and the next are about
        # the mouse itself, which rollback and loading don't move.
        self.hovering = False

        # The click callback the graph had when the mouse button was pressed in its plot, if it hasn't been
        # released, and otherwise None. A press is the start of a click only for the callback it was made for,
        # which the graph may no longer have, as when it's given another or rolled back.
        self.pressed = None

    def __reduce__(self):
        return (Cache, ())


class Graph(renpy.Displayable):
    """
    A displayable that draws a graph. The methods that add to or change the graph return it, so calls can be
    chained::

        define profit = graph.Graph(title="Profit").plot([1, 4, 2], label="2025").plot([2, 5, 6], label="2026").legend()

    `title`, `xlabel`, `ylabel`
        Strings giving the title of the graph, and the labels of its axes. Text tags work in these, and in all the
        other text of a graph. Square brackets do not interpolate.

    `size`
        The (width, height) of the graph. If None, the graph fills the space it's offered, which can be set with
        the xysize property where the graph is added to a screen.

    `theme`
        The graph.Theme that gives the look of the graph. If None, the graph uses graph.default_theme as it is
        each time the graph is drawn.

    Other keyword arguments are position properties of the displayable.

    The values given to the methods are copied, so changing a list afterwards doesn't change the graph. A graph
    can be changed after it has been shown, by calling its methods, and is then drawn again. Like changes to other
    objects that a game's script creates, those calls are undone by rollback.

    A graph with lines can call functions as the mouse moves over it and clicks it, which are given with on_hover
    and on_click. Such a graph should be in a screen, and shown once, at one size.
    """

    # The functions given to on_hover and on_click. These are here for graphs saved before there were any.
    _on_hover = None
    _on_click = None

    def __init__(self, title=None, xlabel=None, ylabel=None, size=None, theme=None, **properties):
        super().__init__(**properties)

        if theme is not None and not isinstance(theme, Theme):
            raise ValueError(f"The theme of a graph.Graph must be a graph.Theme or None, not {theme!r}.")

        if size is not None:
            size = (float(size[0]), float(size[1]))

        # Everything that describes the graph is in the fields below. Each is a number, a string, None, or a
        # tuple of those, and is replaced rather than changed. renpy.Displayable is a revertable object, so
        # rollback restores all of the fields together, and a save made on another thread sees each field either
        # before or after a call.
        self._theme = theme
        self._size = size
        self._title = self._check_text(title, "title")
        self._xlabel = self._check_text(xlabel, "xlabel")
        self._ylabel = self._check_text(ylabel, "ylabel")

        # A tuple with a frozen series, as freeze returns it, for each call to plot, scatter, bar, pie, or radar.
        self._series = ()

        # The (lower, upper) limits asked for, with None where a limit is automatic.
        self._xlim = (None, None)
        self._ylim = (None, None)

        # The (ticks, labels, format) asked for, with None where one is automatic.
        self._xticks = (None, None, None)
        self._yticks = (None, None, None)

        # The location of the legend as parse_loc returns it, and if it's shown.
        self._legend = (("in", 1.0, 0.0), False)

        # If the grid is shown, where None leaves it to the theme, and the axes that have grid lines.
        self._grid = (None, "both")

        # The Canvas that draws this graph. This field is never assigned again, so that rollback, which restores
        # the fields above, leaves the graph with the same Cache. The key in the cache then shows that the canvas
        # is for a graph that has since changed.
        self._cache = Cache()

    ###########################################################################
    # Checks.

    @staticmethod
    def _check_text(text, name):
        if text is not None and not isinstance(text, str):
            raise ValueError(f"{name} must be a string or None, not {text!r}.")

        return text

    def _check_kind(self, kind):
        """
        Raises ValueError if a series of `kind` can't be added to this graph.
        """

        current = self.kind

        if current is not None and current != kind:
            raise ValueError("A graph can't mix line, scatter, and bar series with a pie chart or a radar plot.")

    def _check_axes(self, xkind, ykind):
        """
        Raises ValueError if values of the given kinds can't share the axes of the series this graph has.
        """

        for axis, kind in (("x", xkind), ("y", ykind)):
            current = find_axis_kind(self._series, axis)

            if kind is not None and current is not None and kind != current:
                raise ValueError(
                    f"The {axis} values are {kind}s, but the {axis} values of the series already on the graph "
                    f"are {current}s."
                )

    @staticmethod
    def _check_number(value, name, least=None, most=None, none=False):
        """
        Returns `value` as a float, raising ValueError if it isn't a finite number from `least` to `most`. If
        `none` is true, None is allowed, and returned.
        """

        if value is None and none:
            return None

        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number, not {value!r}.")

        if (least is not None and value < least) or (most is not None and value > most):
            raise ValueError(f"{name} is out of range: {value!r}.")

        return float(value)

    @staticmethod
    def _check_marker(marker):
        if marker is not None and marker not in MARKERS:
            raise ValueError("{!r} is not a marker. The markers are {}.".format(marker, ", ".join(MARKERS)))

        return marker

    def _convert_xy(self, x, y, what):
        """
        Checks the x and y values of a series, and returns (xkind, x, ykind, y).
        """

        xkind, x = convert_values(x, "The x values of " + what)
        ykind, y = convert_values(y, "The y values of " + what, missing=True)

        if len(x) != len(y):
            raise ValueError(f"{what} was given {len(x)} x values and {len(y)} y values.")

        self._check_axes(xkind, ykind)

        return xkind, x, ykind, y

    def _changed(self):
        """
        Called when the graph has changed, to make it be drawn again.
        """

        self._cache.built = None
        renpy.redraw(self, 0)

        return self

    ###########################################################################
    # Series.

    @property
    def kind(self):
        """
        The kind of graph this is: "cartesian" when it has line, scatter, or bar series, "pie", "radar", or None
        when nothing has been added to it.
        """

        return find_kind(self._series)

    def plot(
        self, x, y=None, label=None, color=None, linewidth=None, linestyle="-", marker=None, markersize=None, fill=None
    ):
        """
        Adds a line through the points with the given `x` and `y` values. If only one sequence is given, it is
        the y values, and the x values are 0, 1, 2, and so on. Each of `x` and `y` may be numbers, datetime or
        date objects, or strings. A y value of None or NaN is a gap in the line.

        `label`
            The name of the line in the legend. If None, it isn't in the legend.

        `color`
            The color of the line. If None, it is the next color of the theme's palette.

        `linewidth`
            The width of the line, where None is the theme's. 0 draws only the markers.

        `linestyle`
            "-" for a solid line, "--" for dashes, ":" for dots, "-." for dashes and dots, or a tuple of the
            lengths, in pixels, that are alternately drawn and skipped.

        `marker`
            None, or the shape drawn at each point: "o", "s", "^", "v", "D", "x", "+", or "*".

        `markersize`
            The size of the markers, where None is the theme's.

        `fill`
            None, or the opacity that the area between the line and 0 is filled with.
        """

        self._check_kind("cartesian")

        if y is None:
            y = tuple(x)
            x = [float(i) for i in range(len(y))]

        xkind, x, ykind, y = self._convert_xy(x, y, "plot")

        series = freeze(
            type="line",
            x=x,
            y=y,
            xkind=xkind,
            ykind=ykind,
            label=self._check_text(label, "label"),
            color=convert_color(color),
            linewidth=self._check_number(linewidth, "linewidth", least=0, none=True),
            linestyle=convert_linestyle(linestyle),
            marker=self._check_marker(marker),
            markersize=self._check_number(markersize, "markersize", least=0, none=True),
            fill=self._check_number(fill, "fill", least=0, most=1, none=True),
        )

        self._series = self._series + (series,)
        return self._changed()

    def scatter(self, x, y, label=None, color=None, marker="o", size=None):
        """
        Adds a marker at each of the points with the given `x` and `y` values, which are as for `plot`. A point
        with a y value of None or NaN isn't drawn.

        `label`, `color`
            As for `plot`.

        `marker`
            The shape of the markers: "o", "s", "^", "v", "D", "x", "+", or "*".

        `size`
            The size of the markers: None for the theme's, a number, or a sequence with a number for each point.
        """

        self._check_kind("cartesian")

        xkind, x, ykind, y = self._convert_xy(x, y, "scatter")

        if marker is None:
            raise ValueError("scatter needs a marker.")

        sizes = None

        if size is not None and not isinstance(size, (int, float)):
            sizes = tuple(self._check_number(i, "size", least=0) for i in size)
            size = None

            if len(sizes) != len(x):
                raise ValueError(f"scatter was given {len(x)} points and {len(sizes)} sizes.")

        series = freeze(
            type="scatter",
            x=x,
            y=y,
            xkind=xkind,
            ykind=ykind,
            label=self._check_text(label, "label"),
            color=convert_color(color),
            marker=self._check_marker(marker),
            markersize=self._check_number(size, "size", least=0, none=True),
            sizes=sizes,
        )

        self._series = self._series + (series,)
        return self._changed()

    def bar(self, x, height, label=None, color=None, width=0.8, stack=None):
        """
        Adds a bar at each of the `x` values, which are as for `plot`, with the given `height`, a sequence of
        numbers. A height of None or NaN leaves that bar out.

        The bars of each call are drawn beside those of the other calls, unless `stack` is given.

        `label`, `color`
            As for `plot`.

        `width`
            The fraction of the distance between adjacent x values that the bars at one x value fill, together.

        `stack`
            If not None, a string or number that names a stack. The bars of calls that give the same stack are
            stacked on top of each other, with negative bars stacked below 0. Each stack is drawn beside the
            other stacks, and the bars that aren't stacked.
        """

        self._check_kind("cartesian")

        xkind, x, ykind, y = self._convert_xy(x, height, "bar")

        if ykind not in (None, "number"):
            raise ValueError("The heights of bars must be numbers.")

        if stack is not None and not isinstance(stack, (str, int, float)):
            raise ValueError(f"stack must be a string, a number, or None, not {stack!r}.")

        width = self._check_number(width, "width", least=0, most=1)

        if width == 0:
            raise ValueError("width must be more than 0.")

        series = freeze(
            type="bar",
            x=x,
            y=y,
            xkind=xkind,
            ykind=ykind or "number",
            label=self._check_text(label, "label"),
            color=convert_color(color),
            width=width,
            stack=stack,
        )

        self._series = self._series + (series,)
        return self._changed()

    def pie(self, values, labels=None, colors=None, startangle=90, counterclock=True, explode=None, fmt=None, hole=0.0):
        """
        Makes this graph a pie chart, with a slice for each of `values`, which are numbers that are 0 or more. A
        graph can have one pie, and a graph with a pie can't have anything else.

        `labels`
            None, or a sequence with a string or None for each slice. The labels are drawn around the pie, or in
            the legend when `legend` has been called.

        `colors`
            None, or a sequence of colors that the slices are given in turn, in place of the theme's palette.

        `startangle`
            The angle the first slice starts at, in degrees counterclockwise from the right.

        `counterclock`
            If true, the slices follow each other counterclockwise. If false, clockwise.

        `explode`
            None, a number, or a sequence with a number for each slice, giving how far the slice is moved out
            from the center, as a fraction of the radius.

        `fmt`
            None, or a format string that is given the percentage of each slice, and makes the text that's
            written on it, like "{:.0f}%".

        `hole`
            The radius of a hole in the middle of the pie, as a fraction of the radius, which makes a donut.
        """

        if self._series:
            if self.kind == "pie":
                raise ValueError("A graph can only have one pie.")

            self._check_kind("pie")

        kind, values = convert_values(values, "The values of pie")

        if kind not in (None, "number") or any(v < 0 for v in values):
            raise ValueError("The values of pie must be numbers that are 0 or more.")

        if labels is not None:
            labels = tuple(self._check_text(i, "A pie label") for i in labels)

            if len(labels) != len(values):
                raise ValueError(f"pie was given {len(values)} values and {len(labels)} labels.")

        if colors is not None:
            colors = tuple(convert_color(i) for i in colors)

            if not colors or None in colors:
                raise ValueError("colors must be None or a sequence of colors.")

        if explode is None:
            explode = 0.0

        if isinstance(explode, (int, float)):
            explode = (self._check_number(explode, "explode", least=0),) * len(values)
        else:
            explode = tuple(self._check_number(i, "explode", least=0) for i in explode)

            if len(explode) != len(values):
                raise ValueError(f"pie was given {len(values)} values and {len(explode)} explode distances.")

        if fmt is not None:
            try:
                self._check_text(fmt.format(50.0), "fmt")
            except Exception:
                raise ValueError(f"{fmt!r} is not a format string that takes one number.")

        series = freeze(
            type="pie",
            values=values,
            labels=labels,
            colors=colors,
            startangle=self._check_number(startangle, "startangle"),
            counterclock=bool(counterclock),
            explode=explode or (0.0,),
            fmt=fmt,
            hole=self._check_number(hole, "hole", least=0, most=0.95),
        )

        self._series = self._series + (series,)
        return self._changed()

    def radar(self, labels, values, label=None, color=None, linewidth=None, linestyle="-", marker=None, fill=0.25):
        """
        Makes this graph a radar plot, and adds a series to it. A radar plot has a spoke for each of `labels`,
        a sequence of three or more strings, and the series has a point on each spoke, at the distance given by
        the matching one of `values`, a sequence of numbers. Each call must give the same labels.

        `ylim` and `yticks` set the limits and the rings of a radar plot.

        `label`, `color`, `linewidth`, `linestyle`, `marker`
            As for `plot`.

        `fill`
            The opacity that the inside of the series is filled with. 0 or None doesn't fill it.
        """

        self._check_kind("radar")

        labels = tuple(self._check_text(i, "A radar label") for i in labels)

        if len(labels) < 3 or None in labels:
            raise ValueError("radar needs three or more labels.")

        if self._series and dict(self._series[0])["labels"] != labels:
            raise ValueError("Each series of a radar plot must have the same labels.")

        kind, values = convert_values(values, "The values of radar")

        if kind not in (None, "number"):
            raise ValueError("The values of radar must be numbers.")

        if len(values) != len(labels):
            raise ValueError(f"radar was given {len(labels)} labels and {len(values)} values.")

        series = freeze(
            type="radar",
            labels=labels,
            values=values,
            label=self._check_text(label, "label"),
            color=convert_color(color),
            linewidth=self._check_number(linewidth, "linewidth", least=0, none=True),
            linestyle=convert_linestyle(linestyle),
            marker=self._check_marker(marker),
            markersize=None,
            fill=self._check_number(fill, "fill", least=0, most=1, none=True),
        )

        self._series = self._series + (series,)
        return self._changed()

    ###########################################################################
    # Axes and labels.

    def _convert_lim(self, lo, hi, axis):
        name = axis + "lim"
        lo = convert_limit(lo, "The lower limit of " + name)
        hi = convert_limit(hi, "The upper limit of " + name)

        if lo is not None and hi is not None and lo >= hi:
            raise ValueError(f"The lower limit of {name} must be less than the upper limit.")

        return (lo, hi)

    def xlim(self, lo=None, hi=None):
        """
        Sets the limits of the x axis. Each of `lo` and `hi` is a number, a datetime or date on an axis of times,
        or None to have that limit chosen to fit the data. On an axis of strings, the first string is at 0, the
        second at 1, and so on. Limits that are too close together to place the data between are moved apart.
        """

        self._xlim = self._convert_lim(lo, hi, "x")
        return self._changed()

    def ylim(self, lo=None, hi=None):
        """
        Sets the limits of the y axis, or of the distance from the center of a radar plot, as `xlim` does.
        """

        self._ylim = self._convert_lim(lo, hi, "y")
        return self._changed()

    def _convert_ticks(self, ticks, labels, fmt, axis):
        name = axis + "ticks"

        original = None if ticks is None else tuple(ticks)

        if original is not None:
            kind = classify_values(original)

            if any(is_missing(i) for i in original):
                raise ValueError(f"The ticks of {name} can't be None.")

            if kind == "time":
                ticks = tuple(convert_time(i) for i in original)
            elif kind == "number":
                ticks = tuple(float(i) for i in original)

                if not all(abs(i) <= LARGEST for i in ticks):
                    raise ValueError(f"The ticks of {name} must be at most 1e100 from 0.")
            else:
                ticks = original

        if labels is not None:
            if original is None:
                raise ValueError(f"{name} can only be given labels when it is given ticks.")

            if callable(labels):
                labels = tuple(labels(i) for i in original)
            else:
                labels = tuple(labels)

            if len(labels) != len(original):
                raise ValueError(f"{name} was given {len(original)} ticks and {len(labels)} labels.")

            if not all(isinstance(i, str) for i in labels):
                raise ValueError(f"The labels of {name} must be strings.")

        if fmt is not None:
            if not isinstance(fmt, str):
                raise ValueError(f"The fmt of {name} must be a string.")

            # On an axis of times this is a strftime format, which is used as it is. Otherwise, this finds a
            # format that can't be used with a number now, and not when the graph is drawn.
            if self.kind == "radar" or find_axis_kind(self._series, axis) != "time":
                try:
                    fmt.format(0.5)
                except (ValueError, LookupError, TypeError, AttributeError):
                    raise ValueError(f"The fmt of {name} can't format a number: {fmt!r}.")

        return (ticks, labels, fmt)

    def xticks(self, ticks=None, labels=None, fmt=None):
        """
        Sets the ticks of the x axis.

        `ticks`
            A sequence of the values that have ticks, which replace the ones that are chosen automatically. On an
            axis of strings, these are some of the strings. Ticks that are outside the limits aren't drawn. If
            None, the ticks are chosen automatically.

        `labels`
            The text of each of `ticks`: a sequence of strings, or a function that is called with each tick as it
            was given, and returns a string. If None, the text is made from the tick.

        `fmt`
            A format string that makes the text of a tick that isn't given by `labels`. On an axis of numbers
            it is given the number, as in "{:.1f}%", and on an axis of times it is a strftime format, like
            "%H:%M". A strftime format that has braces in it has to be set after the times are added to
            the graph, as until then it is checked as a format for numbers.
        """

        self._xticks = self._convert_ticks(ticks, labels, fmt, "x")
        return self._changed()

    def yticks(self, ticks=None, labels=None, fmt=None):
        """
        Sets the ticks of the y axis, or the rings of a radar plot, as `xticks` does.
        """

        self._yticks = self._convert_ticks(ticks, labels, fmt, "y")
        return self._changed()

    def title(self, text):
        """
        Sets the title of the graph, a string or None.
        """

        self._title = self._check_text(text, "title")
        return self._changed()

    def xlabel(self, text):
        """
        Sets the label of the x axis, a string or None.
        """

        self._xlabel = self._check_text(text, "xlabel")
        return self._changed()

    def ylabel(self, text):
        """
        Sets the label of the y axis, a string or None.
        """

        self._ylabel = self._check_text(text, "ylabel")
        return self._changed()

    def legend(self, loc="upper right", show=True):
        """
        Shows a legend, with an entry for each series that was given a label, or each labelled slice of a pie.

        `loc`
            Where the legend is. "right" and "bottom" put it beside or below the plot. To put it inside the plot,
            give one of "upper", "center", and "lower", followed by one of "left", "center", and "right", like
            "upper left".

        `show`
            If false, the legend is hidden.
        """

        self._legend = (parse_loc(loc), bool(show))
        return self._changed()

    def grid(self, show=True, axis="both"):
        """
        Shows or hides the grid.

        `show`
            True to show the grid, False to hide it, or None to do what the theme says.

        `axis`
            "both", "x" for only the lines at the ticks of the x axis, or "y".
        """

        if axis not in ("both", "x", "y"):
            raise ValueError(f"axis must be 'both', 'x', or 'y', not {axis!r}.")

        self._grid = (None if show is None else bool(show), axis)
        return self._changed()

    ###########################################################################
    # The mouse.

    @staticmethod
    def _check_callback(callback, name):
        if callback is not None and not callable(callback):
            raise ValueError(f"The function given to {name} must be callable or None, not {callback!r}.")

        return callback

    def on_hover(self, callback):
        """
        Has `callback` called when the mouse moves, while it is over the plot of a graph that has lines. It is
        called with a graph.Location, which has the position of the mouse, the values there, and for each line,
        the nearest of its points and where the line is at the mouse. When the mouse moves and has left the plot,
        it is called once with None. What it returns is ignored. None removes the function.

        The function is called as the mouse moves, and not when the game is rolled back or loaded, so what it
        shows is best kept out of the variables that those restore. It can be called with None at any time, and
        isn't when the graph is hidden, or the game is loaded, with the mouse over it, so a game also forgets
        what it was given when it hides the graph, and after loading. To have a screen show what it stored, it calls
        renpy.restart_interaction. If the graph is in a variable that is saved, the function must be one that can
        be saved, which a lambda isn't.

        On a touch screen, it is called while a finger is dragged over the plot.
        """

        self._on_hover = self._check_callback(callback, "on_hover")
        return self

    def on_click(self, callback):
        """
        Has `callback` called when the plot of a graph that has lines is clicked or tapped: when the mouse button
        is pressed and then released over it. It is called with a graph.Location, as for `on_hover`. If it returns
        a value other than None, the interaction ends with that value, as it does for an action. Otherwise the
        click does nothing else, such as advancing the game. None removes the function.

        Ren'Py gives a click to what is on top first, so a graph that is clicked should be in a screen, where it
        is above the dialogue, and not under a button.
        """

        self._on_click = self._check_callback(callback, "on_click")
        return self

    ###########################################################################
    # Drawing.

    def get_state(self):
        """
        Returns a dict that describes the graph, for build_plan.
        """

        return {
            "title": self._title,
            "xlabel": self._xlabel,
            "ylabel": self._ylabel,
            "series": self._series,
            "xlim": self._xlim,
            "ylim": self._ylim,
            "xticks": self._xticks,
            "yticks": self._yticks,
            "legend": self._legend,
            "grid": self._grid,
        }

    def get_theme(self):
        """
        Returns the theme that gives the look of the graph: the one it was given, or graph.default_theme.
        """

        theme = self._theme if self._theme is not None else default_theme

        if not isinstance(theme, Theme):
            raise ValueError(f"graph.default_theme must be a graph.Theme, not {theme!r}.")

        return theme

    def get_key(self):
        """
        Returns a tuple of everything, apart from its size, that what is drawn for the graph depends on. A canvas
        that was drawn when this was different is out of date.
        """

        return (self.get_text_defaults(), self.get_theme(), tuple(self.get_state().values()))

    def get_text_defaults(self):
        """
        Returns what the size of the graph's text depends on, apart from the graph and its theme: the font,
        size, and color of style.default, followed by the preferences and language that change text.
        """

        import store

        preferences = store._preferences
        default = style.default

        return (
            default.font,
            default.size,
            Color(default.color),
            preferences.font_size,
            preferences.font_transform,
            preferences.font_line_spacing,
            preferences.language,
        )

    def plan(self, width, height, measure=None):
        """
        Returns what is drawn for this graph at the given size, as build_plan returns it.

        `measure`
            If not None, a function that is used in place of Ren'Py to measure text. It is called with a string
            and a dict of text properties, and returns a (width, height) tuple.
        """

        return self.build(width, height, measure)[0]

    def build(self, width, height, measure=None):
        """
        Returns a (plan, geometry) tuple, with what is drawn for this graph at the given size, and where its lines
        are, as build_graph returns them. `measure` is as for `plan`.
        """

        if measure is None:

            def measure(text, properties):
                return measure_text(text, properties, width, height)

        return build_graph(self.get_state(), self.get_theme(), width, height, measure, self.get_text_defaults())

    def per_interact(self):
        # The methods that change the graph have it drawn again. This does that for the changes that are made
        # without calling one: to the text defaults and the default theme, and by rollback, which restores the
        # fields of the graph.
        built = self._cache.built

        if built is not None and built[0][2:] != self.get_key():
            self._changed()

    def visit(self):
        built = self._cache.built
        return [] if built is None else [built[1]]

    def render(self, width, height, st, at):
        if self._size is not None:
            width, height = self._size

        if width < 1 or height < 1:
            # Nothing is drawn, so there is nothing for the mouse to be over.
            self._cache.built = None
            return renpy.Render(0, 0)

        key = (width, height, *self.get_key())
        built = self._cache.built

        if built is not None and built[0] == key:
            canvas = built[1]
            child = renpy.render(canvas, width, height, st, at)

        else:
            plan, geometry = self.build(width, height)

            canvas = Canvas((width, height))
            draw_plan(canvas, plan)

            # The canvas makes its mesh when it's rendered, which can fail. It only replaces the canvas that was
            # kept once that has worked.
            child = renpy.render(canvas, width, height, st, at)
            self._cache.built = (key, canvas, geometry)

        rv = renpy.Render(width, height)
        rv.blit(child, (0, 0))

        return rv

    def event(self, ev, x, y, st):
        if self._on_hover is None and self._on_click is None:
            return None

        if ev.type == pygame.MOUSEMOTION:
            what = "motion"
        elif renpy.map_event(ev, "mousedown_1"):
            what = "down"
        elif renpy.map_event(ev, "mouseup_1"):
            what = "up"
        elif ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and ev.button == 1:
            # The button with a key held that makes it something other than a click.
            what = "cancel"
        else:
            return None

        cache = self._cache
        built = cache.built
        location = locate(built[2], x, y) if built is not None else None

        action, cache.hovering, pressed = decide_event(
            what,
            built is not None,
            location is not None,
            cache.hovering,
            cache.pressed is not None and cache.pressed == self._on_click,
            self._on_hover is not None,
            self._on_click is not None,
        )

        cache.pressed = self._on_click if pressed else None

        if action == "hover":
            self._on_hover(location)

        elif action == "leave":
            self._on_hover(None)

        elif action == "click":
            rv = self._on_click(location)

            if rv is not None:
                return rv

            # The click was for the graph, and so doesn't also advance the game.
            raise renpy.IgnoreEvent()

        return None
