# Tests of the graphing library in libs/graph/graph_ren.py. Run them with:
#
#     ./scripts/run-headless.sh scratch/graph_demo test --report-detailed
#
# The tests don't cover how a graph looks. To check that, look at the pages of the demo.

init python in graph_tests:

    import datetime
    import math
    import pickle

    import pygame

    import store
    from store import graph, Color, NoRollback, python_list

    save_slot = "_graph_tests"

    RED = Color("#f00")

    def close(a, b):
        """
        Returns true if `a` and `b` are numbers that are nearly equal, or sequences of the same length with items
        that are close to each other.
        """

        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return abs(a - b) <= 1e-6

        if a is None or b is None or isinstance(a, str) or isinstance(b, str):
            return a == b

        return len(a) == len(b) and all(close(i, j) for i, j in zip(a, b))

    def raises(kind, function, *args):
        """
        Returns true if calling `function` with `args` raises an exception of the type `kind`.
        """

        try:
            function(*args)
        except kind:
            return True

        return False

    def run(code, g):
        """
        Evaluates `code`, a string holding a Python expression that calls a method of the graph `g`. The calls are
        strings so that they can be the parameters of a testcase, which have to be picklable.
        """

        return eval(code, globals(), { "g" : g })

    def seconds(*args):
        """
        Returns the time of datetime.datetime(*args), in seconds since 1970.
        """

        return (datetime.datetime(*args) - datetime.datetime(1970, 1, 1)).total_seconds()

    def measure(text, properties):
        """
        Measures text without rendering it, so that a plan doesn't depend on the font.
        """

        return (8.0 * len(text), 16.0)

    def plan(g, width=400, height=300):
        """
        Returns what graph `g` draws at the given size.
        """

        return g.plan(width, height, measure=measure)

    def find_ops(ops, name, color=None):
        """
        Returns the operations in `ops` that call the Canvas method `name`, and if `color` is given, that draw in it.
        """

        return [ i for i in ops if i[0] == name and (color is None or i[2].get("a_color") == Color(color)) ]

    def find_texts(ops):
        """
        Returns the strings that `ops` draws.
        """

        return [ i[1][0] for i in ops if i[0] == "text" ]

    def find_points(ops):
        """
        Returns every point that the lines, polygons, triangles, and markers in `ops` are drawn through.
        """

        rv = [ ]

        for name, args, _kwargs in ops:
            if name in ("polyline", "polygon", "triangles"):
                rv.extend(args[0])
            elif name == "stamp":
                rv.extend(args[1])

        return rv

    def find_plot_rect(ops, color):
        """
        Returns the (x0, y0, x1, y1) of the first rectangle in `ops` drawn in `color`, which is the area the data is
        drawn in when `color` is the theme's plot_background.
        """

        x, y, w, h = find_ops(ops, "rect", color)[0][1]
        return (x, y, x + w, y + h)

    def is_inside(points, rect):
        """
        Returns true if every one of `points` is inside `rect`, an (x0, y0, x1, y1) tuple.
        """

        return all(rect[0] - 1e-6 <= x <= rect[2] + 1e-6 and rect[1] - 1e-6 <= y <= rect[3] + 1e-6 for x, y in points)

    def find_area(triangles):
        """
        Returns the total area of `triangles`, a flat list of points with three for each triangle.
        """

        rv = 0.0

        for i in range(0, len(triangles), 3):
            (ax, ay), (bx, by), (cx, cy) = triangles[i:i + 3]
            rv += abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2.0

        return rv

    def find_length(dashes):
        """
        Returns the total length of the lines in `dashes`, a list of lists of points.
        """

        return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for dash in dashes for a, b in zip(dash, dash[1:]))

    def is_well_formed(ops):
        """
        Returns true if `ops` can be drawn: every line has two or more points, every polygon three or more, the
        triangles are whole, and every coordinate is finite.
        """

        for name, args, _kwargs in ops:
            if name == "polyline" and len(args[0]) < 2:
                return False

            if name == "polygon" and len(args[0]) < 3:
                return False

            if name == "triangles" and (len(args[0]) % 3 or not args[0]):
                return False

        return all(math.isfinite(x) and math.isfinite(y) for x, y in find_points(ops))

    def render(g, width=400, height=300):
        """
        Renders graph `g` as Ren'Py would, and returns the Canvas it is drawn with, or None if it has none.
        """

        g.render(width, height, 0, 0)

        children = g.visit()
        return children[0] if children else None

    def layout(width, height, sizes, **options):
        """
        Calls graph.compute_layout, with options that have round numbers unless `options` changes them.
        """

        o = { "kind" : "cartesian", "padding" : 10, "spacing" : 8, "tick_length" : 6, "legend_padding" : 4, "swatch" : 20, "legend" : None }
        o.update(options)

        return graph.compute_layout(width, height, sizes, o)

    def count_canvases(value):
        """
        Returns the number of Canvas objects that are pickled when `value` is, as it is when the game is saved.
        """

        import io

        found = [ ]

        class Pickler(pickle.Pickler):
            def persistent_id(self, obj):
                if isinstance(obj, store.Canvas):
                    found.append(obj)

                return None

        Pickler(io.BytesIO(), pickle.HIGHEST_PROTOCOL).dump(value)

        return len(found)

    class Seen(NoRollback):
        """
        Remembers a canvas across a rollback, which would undo an ordinary variable.
        """

        canvas = None

    seen = Seen()

    def is_redrawn(g):
        """
        Returns true once `g` has been drawn with a canvas other than the one that was remembered.
        """

        return g.visit() != [ ] and g.visit()[0] is not seen.canvas

    class FailingGraph(graph.Graph):
        """
        A graph that can't work out what to draw while its `failing` field is true, standing in for a graph that
        fails at one size and not another.
        """

        failing = False

        def build(self, width, height, measure=None):
            if self.failing:
                raise RuntimeError("This graph is failing.")

            return super(FailingGraph, self).build(width, height, measure)

    # A square from (0, 0) to (10, 10), which the geometry tests clip to.
    BOX = (0, 0, 10, 10)

    # An axis of numbers from 0 to 10.
    TEN = ("number", 0.0, 10.0, ())

    def geometry(*lines, x=TEN, y=TEN, rect=(100, 50, 300, 250)):
        """
        Returns where the lines of a graph are, as graph.build_graph does, for lines that are each the (positions
        along x, positions along y) of their points. With the axes and plot it has unless they're given, a value
        is 20 pixels, and (0, 0) is at (100, 250).
        """

        return (rect, x, y, tuple((i, None, RED, tuple(px), tuple(py)) for i, (px, py) in enumerate(lines)))

    def describe(line):
        """
        Returns the fields of a graph.LineLocation that say where it is, to compare.
        """

        return (line.point, line.x, line.y, line.pos, line.interpolated, line.interpolated_pos)

    # A theme that draws the plot in a color nothing else has, so that the tests can find where it is.
    marked = graph.Theme(plot_background="#123456")

    def find_shown_rect(g, width=400, height=300):
        """
        Returns the (x0, y0, x1, y1) of the plot of `g`, a graph with the `marked` theme, as Ren'Py draws it at
        the given size.
        """

        return find_plot_rect(g.plan(width, height), "#123456")

    def find_middle(g, width=400, height=300):
        """
        Returns the (x, y) of the middle of the plot of `g`, as find_shown_rect finds it.
        """

        x0, y0, x1, y1 = find_shown_rect(g, width, height)
        return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)

    class Recorder(NoRollback):
        """
        Remembers what the callbacks of a graph were called with. Rollback leaves it alone.

        `hovers`, `others`, `clicks`
            What record_hover, record_other, and record_click were called with, in order.

        `result`
            What record_click returns.

        `failing`
            If true, record_hover raises RuntimeError once it has recorded what it was called with.

        `changing`
            If not None, a graph that record_hover gives a new title each time it is called.
        """

        def __init__(self):
            self.reset()

        def reset(self):
            self.hovers = python_list()
            self.others = python_list()
            self.clicks = python_list()
            self.result = None
            self.failing = False
            self.changing = None

    recorder = Recorder()

    def record_hover(location):
        recorder.hovers.append(location)

        if recorder.changing is not None:
            recorder.changing.title("Changed {}".format(len(recorder.hovers)))

        if recorder.failing:
            raise RuntimeError("This callback is failing.")

    def record_other(location):
        recorder.others.append(location)

    def record_click(location):
        recorder.clicks.append(location)
        return recorder.result

    def send(g, what, x, y, mod=0):
        """
        Gives graph `g` a mouse event at (`x`, `y`), in pixels from its top left, as Ren'Py would. `what` is
        "motion", "down", or "up", and `mod` is the modifier keys that are held. Returns what the graph's event
        method returns, or "ignored" when it has Ren'Py ignore the event.
        """

        if what == "motion":
            ev = pygame.event.Event(pygame.MOUSEMOTION, pos=(int(x), int(y)), rel=(0, 0), buttons=(0, 0, 0))
        elif what == "down":
            ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(int(x), int(y)), button=1, mod=mod)
        else:
            ev = pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(int(x), int(y)), button=1, mod=mod)

        try:
            return g.event(ev, x, y, 0)
        except renpy.IgnoreEvent:
            return "ignored"

    def make_watched():
        """
        Returns a graph with a line from (0, 0) to (10, 10), limits of 0 and 10, and both recording callbacks.
        """

        g = graph.Graph(theme=marked).plot([ 0, 10 ], [ 0, 10 ]).xlim(0, 10).ylim(0, 10)
        return g.on_hover(record_hover).on_click(record_click)

    def is_at_middle(location, g):
        """
        Returns true if `location` is one that the middle of the plot of `g`, a graph that make_watched made and
        that is 400 by 300, has: the mouse there, the values 5 and 5, and the line passing through it.
        """

        middle = find_middle(g)
        line = location.lines[0]

        return (
            close(location.pos, middle)
            and close((location.x, location.y), (5, 5))
            and close(line.interpolated, 5)
            and close(line.interpolated_pos, middle)
            and line.point in (0, 1)
        )


default graph_tests_graph = None

default graph_tests_watched = None

screen graph_tests_watched():
    add graph_tests_watched pos (100, 100) xysize (400, 300)

label graph_tests_watched:
    $ graph_tests_watched = graph_tests.make_watched()
    show screen graph_tests_watched
    "One."
    "Two."
    $ graph_tests_watched.on_hover(graph_tests.record_other)
    "Three."
    hide screen graph_tests_watched
    "Four."
    return

label graph_tests_story:
    $ graph_tests_graph = graph.Graph(title="Before").plot([ 1, 2, 3 ])
    show expression graph_tests_graph as graph_tests_graph
    "First."
    "Middle."
    $ graph_tests_graph.title("After")
    $ graph_tests_graph.plot([ 3, 1, 2 ])
    "Second."
    hide graph_tests_graph
    "Third."
    return


testsuite graph:

    # The game opens on the main menu, where there is no rollback or loading, so start it. This also recovers when a
    # test leaves the game at the main menu.
    before testcase:
        if screen "main_menu":
            click "Start"

    after testcase:
        run Function(renpy.unlink_save, graph_tests.save_slot)

    ###########################################################################
    # Values, ticks, and limits.

    testcase classify_values:
        description "The kind of an axis comes from its values, ignoring missing ones, and mixed or unknown kinds are errors."
        parameter (values, kind) = [
            ([ 1, 2.5, None ], "number"),
            ([ "a", "b" ], "label"),
            ([ __import__("datetime").date(2026, 1, 1), __import__("datetime").datetime(2026, 1, 1, 12) ], "time"),
            ([ None, float("nan") ], None),
            ([ ], None),
        ]

        assert eval graph.classify_values(values) == kind

    testcase classify_values_rejects:
        description "Values of mixed kinds, or of a type that can't be drawn, raise ValueError."
        parameter values = [ [ 1, "a" ], [ "a", __import__("datetime").date(2026, 1, 1) ], [ object() ], [ [ 1 ] ] ]

        assert eval graph_tests.raises(ValueError, graph.classify_values, values)

    testcase convert_time:
        description "Times become seconds since 1970, with a date at its midnight and an aware datetime at its UTC time."
        parameter (value, expected) = [
            (__import__("datetime").datetime(1970, 1, 2), 86400.0),
            (__import__("datetime").date(1970, 1, 2), 86400.0),
            (__import__("datetime").datetime(1970, 1, 1, 1, tzinfo=__import__("datetime").timezone(__import__("datetime").timedelta(hours=1))), 0.0),
            (5, 5.0),
        ]

        assert eval graph.convert_time(value) == expected

    testcase nice_ticks:
        description "Ticks are round numbers inside the limits, and there are never more than max_ticks of them."
        parameter (lo, hi, max_ticks, expected) = [
            (0, 10, 6, (0, 2, 4, 6, 8, 10)),
            (0, 97, 6, (0, 20, 40, 60, 80)),
            (-1, 1, 5, (-1, -0.5, 0, 0.5, 1)),
            (-7, 3, 7, (-6, -4, -2, 0, 2)),
            (0.001, 0.002, 6, (0.001, 0.0012, 0.0014, 0.0016, 0.0018, 0.002)),
            (5, 5, 6, (5,)),
            (10, 0, 6, (0, 2, 4, 6, 8, 10)),
            # A max_ticks under 2 is treated as 2.
            (0, 10, 1, (0, 10)),
            (0, 10, 0, (0, 10)),
        ]

        assert eval graph.find_nice_ticks(lo, hi, max_ticks) == expected

    testcase format_number:
        description "A tick is written with the digits its step needs, and zero is never negative."
        parameter (value, step, expected) = [
            (2.5, 0.5, "2.5"),
            (3.0, 1.0, "3"),
            (-0.0, 1.0, "0"),
            (0.25, 0.25, "0.25"),
            (1500.0, 500.0, "1500"),
            (-2.0, 0.5, "-2.0"),
            # Numbers that are too long to write out have an exponent.
            (2.5e20, 5e19, "2.5e+20"),
            (1e100, 5e99, "1e+100"),
            (0.0, 5e99, "0"),
            (1.0000000005e16, 5e6, "1.0000000005e+16"),
            (2e-13, 2e-13, "2e-13"),
            (999999.0, 1.0, "999999"),
            (0.0001, 0.0001, "0.0001"),
            # A step of 2.5 takes one more digit than the others.
            (1.25e-5, 2.5e-6, "1.25e-05"),
            (1.5e-5, 2.5e-6, "1.5e-05"),
            (1.25e16, 2.5e15, "1.25e+16"),
            (0.0010025, 2.5e-6, "0.0010025"),
            (7.5e-7, 2.5e-7, "7.5e-07"),
        ]

        assert eval graph.format_number(value, step) == expected

    testcase time_ticks:
        description "Time ticks fall on round hours, days, months, and years, with a format that suits the step."
        parameter (lo, hi, expected, fmt) = [
            # Seconds.
            ((1970, 1, 1), (1970, 1, 1, 0, 0, 10), [ (1970, 1, 1, 0, 0, i) for i in (0, 2, 4, 6, 8, 10) ], "%H:%M:%S"),
            # Hours in one day.
            ((2026, 12, 24, 6), (2026, 12, 24, 19), [ (2026, 12, 24, i) for i in (6, 8, 10, 12, 14, 16, 18) ], "%H:%M"),
            # Hours over more than a day name the day.
            ((2026, 1, 1), (2026, 1, 3), [ (2026, 1, 1), (2026, 1, 1, 12), (2026, 1, 2), (2026, 1, 2, 12), (2026, 1, 3) ], "%b %d %H:%M"),
            # Days.
            ((2026, 3, 1), (2026, 3, 6), [ (2026, 3, i) for i in (1, 2, 3, 4, 5, 6) ], "%b %d"),
            # Weeks begin on Monday. March 2, 2026 is a Monday.
            ((2026, 3, 1), (2026, 4, 1), [ (2026, 3, 2), (2026, 3, 9), (2026, 3, 16), (2026, 3, 23), (2026, 3, 30) ], "%b %d"),
            # Months begin on the first, and the limits don't have to.
            ((2026, 1, 15), (2026, 5, 20), [ (2026, i, 1) for i in (2, 3, 4, 5) ], "%b %Y"),
            # Years.
            ((2019, 1, 1), (2025, 10, 1), [ (i, 1, 1) for i in range(2019, 2026) ], "%Y"),
            # Decades.
            ((1900, 6, 1), (1960, 1, 1), [ (i, 1, 1) for i in range(1910, 1961, 10) ], "%Y"),
            # Parts of a second.
            ((2026, 1, 1, 0, 0, 0, 200000), (2026, 1, 1, 0, 0, 0, 700000), [ (2026, 1, 1, 0, 0, 0, i * 100000) for i in (2, 3, 4, 5, 6, 7) ], "%H:%M:%S.<milliseconds>"),
        ]

        $ ticks = graph.find_time_ticks(graph_tests.seconds(*lo), graph_tests.seconds(*hi), 7)
        $ expected = tuple(graph_tests.seconds(*i) for i in expected)

        # Times that have parts of a second aren't exact multiples of the step.
        assert eval (graph_tests.close(ticks[0], expected) if "milliseconds" in fmt else ticks[0] == expected)
        assert eval ticks[1] == fmt

    testcase time_format:
        description "A time is written with its format, parts of a second as milliseconds, and a time that can't be written is left empty."

        assert eval graph.format_time(graph_tests.seconds(2026, 1, 1, 13, 5, 9, 250000), graph.SUBSECOND_FORMAT) == "13:05:09.250"
        assert eval graph.format_time(graph_tests.seconds(2026, 1, 1, 13, 5, 9, 999600), graph.SUBSECOND_FORMAT) == "13:05:10.000"

        # A format that is asked for is strftime's, with all six digits of its %f.
        assert eval graph.format_time(graph_tests.seconds(2026, 1, 1, 13, 5, 9, 250000), "%H:%M:%S.%f") == "13:05:09.250000"
        assert eval graph.format_time(graph_tests.seconds(2026, 1, 1, 13, 5), "%H:%M") == "13:05"
        assert eval graph.format_time(1e18, "%Y") == ""

    testcase time_ticks_limit:
        description "Time ticks stay under max_ticks at every scale, and inside the limits."
        parameter span = [ 3.0, 100.0, 5000.0, 1e5, 1e6, 3e7, 1e9, 1e11 ]
        parameter max_ticks = [ 2, 5, 9 ]

        $ ticks = graph.find_time_ticks(1e9, 1e9 + span, max_ticks)[0]
        assert eval 1 <= len(ticks) <= max_ticks
        assert eval all(1e9 <= i <= 1e9 + span for i in ticks)

    testcase limits:
        description "Automatic limits are widened to round numbers that fit max_ticks, and an explicit limit is used exactly."
        parameter (args, kwargs, expected) = [
            ((3, 97, "number"), { }, (0, 100)),
            ((-42, 82, "number"), { }, (-50, 100)),
            ((3, 97, "number"), { "nice" : False }, (3, 97)),
            # Equal limits are widened, so the axis has some length.
            ((5, 5, "number"), { }, (4.5, 5.5)),
            # More so when they are too large for a half to change them.
            ((1e16, 1e16, "number"), { }, (1e16 - 1e7, 1e16 + 1e7)),
            ((1000, 1000, "time"), { }, (1000 - 86400, 1000 + 86400)),
            # Times are not widened to round numbers.
            ((10, 5000, "time"), { }, (10, 5000)),
            # A label axis has half a step around the first and last labels.
            ((0, 4, "label"), { }, (-0.5, 4.5)),
            # Without data.
            ((None, None, "number"), { }, (0, 1)),
            ((None, None, "label"), { }, (-0.5, 0.5)),
            # Bars include zero, unless an explicit limit leaves it out.
            ((2, 9, "number"), { "include_zero" : True }, (0, 10)),
            ((-9, -2, "number"), { "include_zero" : True }, (-10, 0)),
            ((2, 9, "number"), { "include_zero" : True, "user_lo" : 5 }, (5, 10)),
            # One explicit limit leaves the other automatic.
            ((2, 9, "number"), { "user_lo" : 1 }, (1, 10)),
            ((2, 9, "number"), { "user_hi" : 7.5 }, (2, 7.5)),
            ((2, 9, "number"), { "user_lo" : -3, "user_hi" : 30 }, (-3, 30)),
            # An explicit limit past the data moves the automatic one, to keep the span of the data.
            ((0, 10, "number"), { "user_lo" : 20 }, (20, 30)),
            # With two ticks, limits on both sides of zero still take three round numbers.
            ((-1, 1, "number"), { "max_ticks" : 2 }, (-1, 1)),
            ((-3, 40, "number"), { "max_ticks" : 2 }, (-50, 50)),
            ((2, 9, "number"), { "max_ticks" : 2 }, (0, 10)),
            ((0, 10, "number"), { "user_hi" : -5 }, (-15, -5)),
        ]

        assert eval graph.find_limits(*args, **kwargs) == expected

    testcase limits_apart:
        description "The limits of an axis are always far enough apart to place data and ticks between them, however large, small, or close together the data is."
        parameter (args, kwargs) = [
            ((1e16, 1e16, "number"), { }),
            ((1e100, 1e100, "number"), { }),
            ((-1e100, 1e100, "number"), { }),
            ((1e16, 1e16 + 2, "number"), { }),
            ((0, 1e-18, "number"), { }),
            ((0, 1e-310, "number"), { }),
            ((0, 5e-324, "number"), { }),
            ((1e17, 1e17, "number"), { "user_lo" : 1e17 }),
            ((0, 1, "number"), { "user_hi" : -1e20 }),
            ((0, 1, "number"), { "user_lo" : 1, "include_zero" : True }),
            ((1.8e9, 1.8e9 + 1e-5, "time"), { }),
            ((1.8e9, 1.8e9, "time"), { "user_lo" : 1.8e9 }),
        ]

        $ lo, hi = graph.find_limits(*args, **kwargs)
        assert eval hi - lo >= graph.find_least_span(lo, hi, args[2])
        assert eval lo <= args[0] or "user_lo" in kwargs
        assert eval hi >= args[1] or "user_hi" in kwargs

        # The ticks are different numbers, and are inside the limits.
        $ ticks = graph.resolve_ticks(args[2], lo, hi, [ ], (None, None, None), 7)
        assert eval len({ i[0] for i in ticks }) == len(ticks) >= 1
        assert eval all(lo <= i[0] <= hi for i in ticks)

    testcase limits_too_close:
        description "Limits that are both asked for, and are too close together to place ticks between, are moved apart around their middle."

        $ lo, hi = graph.find_limits(0, 1, "number", user_lo=0, user_hi=1e-18)
        assert eval lo < 0 and hi > 1e-18 and abs((hi - lo) - 2e-12) < 1e-15

        $ lo, hi = graph.find_limits(0, 1, "number", user_lo=1e16, user_hi=1e16 + 2)
        assert eval lo < 1e16 and hi > 1e16 + 2 and abs((hi - lo) - 2e7) < 10

        $ start = graph_tests.seconds(2026, 1, 1)
        $ lo, hi = graph.find_limits(0, 1, "time", user_lo=start, user_hi=start + 0.0001)
        assert eval lo < start and hi > start + 0.0001 and abs((hi - lo) - 0.003) < 1e-5

        # Limits that are far enough apart are used as they are.
        assert eval graph.find_limits(0, 1, "number", user_lo=0, user_hi=1e-9) == (0, 1e-9)

    testcase limits_reversed:
        description "Limits that are both asked for, with the upper not more than the lower, are an error."
        parameter (lo, hi) = [ (2, 1), (1, 1) ]

        assert eval graph_tests.raises(ValueError, graph.find_limits, 0, 1, "number", lo, hi)

    testcase limits_distinct:
        description "The upper limit is more than the lower, even where one that is asked for is so large that floats near it are far apart."
        parameter (kind, user_lo, user_hi) = [
            ("number", 1e100, None),
            ("number", None, 1e100),
            ("number", None, -1e100),
            ("time", 1e100, None),
            ("time", None, 1e100),
            ("time", -1e100, None),
            ("time", 1e100, 1e100 * (1 + 2 ** -52)),
        ]

        $ lo, hi = graph.find_limits(0, 1, kind, user_lo=user_lo, user_hi=user_hi)
        assert eval hi > lo
        assert eval user_lo is None or user_hi is not None or lo == user_lo
        assert eval user_hi is None or user_lo is not None or hi == user_hi

    testcase ticks_one_form:
        description "The ticks of an axis are all written out, or all written with an exponent."
        parameter (lo, hi, expected) = [
            (0, 0.0002, [ "0.00000", "0.00005", "0.00010", "0.00015", "0.00020" ]),
            (0, 0.00002, [ "0", "5e-06", "1e-05", "1.5e-05", "2e-05" ]),
            (0, 2e15, [ "0", "5e+14", "1e+15", "1.5e+15", "2e+15" ]),
            (0, 2e14, [ "0", "50000000000000", "100000000000000", "150000000000000", "200000000000000" ]),
        ]

        assert eval [ i[1] for i in graph.resolve_ticks("number", lo, hi, [ ], (None, None, None), 7) ] == expected

    testcase ticks_explicit:
        description "Explicit ticks keep their labels, are dropped outside the limits, and can name the labels of a label axis."
        parameter (args, expected) = [
            (("number", 0, 10, [ ], ((0.0, 5.0, 50.0), None, None), 7), ((0.0, "0"), (5.0, "5"))),
            (("number", 0, 10, [ ], ((0.0, 5.0, 50.0), ("a", "b", "c"), None), 7), ((0.0, "a"), (5.0, "b"))),
            (("number", 0, 10, [ ], ((2.5,), None, "{:.2f}%"), 7), ((2.5, "2.50%"),)),
            # Ticks that are close together for their size are written with the digits that tell them apart.
            (("number", 0, 2e6, [ ], ((1000000.0, 1000001.0, 0.125), None, None), 7), ((1000000.0, "1000000"), (1000001.0, "1000001"), (0.125, "0.125"))),
            (("number", 0, 1, [ ], (None, None, "{:.0%}"), 3), ((0.0, "0%"), (0.5, "50%"), (1.0, "100%"))),
            (("label", -0.5, 2.5, [ "x", "y", "z" ], (None, None, None), 7), ((0.0, "x"), (1.0, "y"), (2.0, "z"))),
            (("label", -0.5, 2.5, [ "x", "y", "z" ], (("z", "q", "x"), None, None), 7), ((2.0, "z"), (0.0, "x"))),
            (("time", 0, 86400, [ ], ((43200.0,), None, "%H h"), 7), ((43200.0, "12 h"),)),
            # A time past the year 9999 can't be written, and gets a tick without a label.
            (("time", 0, 1e18, [ ], ((5e17,), None, None), 7), ((5e17, ""),)),
        ]

        assert eval graph.resolve_ticks(*args) == expected

    ###########################################################################
    # Geometry.

    testcase clip_segment:
        description "A line is cut where it leaves the rectangle, and one that misses it is dropped."
        parameter (p0, p1, expected) = [
            ((1, 1), (5, 5), ((1, 1), (5, 5))),
            ((-5, 5), (5, 5), ((0, 5), (5, 5))),
            ((-5, 5), (15, 5), ((0, 5), (10, 5))),
            ((5, -10), (5, 30), ((5, 0), (5, 10))),
            ((-5, -5), (-1, 20), None),
            # This passes a corner of the box without touching it.
            ((-5, 4), (4, -5), None),
            # Points that are very far away don't lose the place where the line crosses the box.
            ((-1e30, 5), (1e12, 5), ((0, 5), (10, 5))),
            ((-1e30, -1e30), (1e12, 1e12), ((0, 0), (10, 10))),
            ((5, 5), (5 + 1e30, 5 + 3e30), ((5, 5), (5 + 5 / 3.0, 10))),
            ((2, -1e100), (2, 1e100), ((2, 0), (2, 10))),
            # The far point is too far away to work out the crossing from, so it comes from the near one.
            ((-1e30, -1e29), (5, 5), ((0, 4.5), (5, 5))),
            ((5, 5), (-1e30, -1e29), ((5, 5), (0, 4.5))),
            # Both points are too far away, and the line passes far outside the box.
            ((-1e30, -1e30 + 2e14), (1e30, 1e30 + 2e14), None),
            ((-1e30, -1e30), (1e30, 1e30), ((0, 0), (10, 10))),
        ]

        assert eval graph_tests.close(graph.clip_segment(p0, p1, graph_tests.BOX), expected)

    testcase clip_segment_far:
        description "A line between two points that are both very far away is cut where it really crosses a rectangle that isn't at the origin."

        assert eval graph_tests.close(graph.clip_segment((-1e30, -1e30), (1e30, 1e30), (20, 10, 100, 100)), ((20, 20), (100, 100)))
        assert eval graph_tests.close(graph.clip_segment((-1e30, 3e30), (1e30, -3e30), (-30, 10, 100, 100)), ((-30, 90), (-10 / 3.0, 10)))

    testcase clip_polyline:
        description "A line through several points is split where it leaves the rectangle and at gaps, and lone points are dropped."
        parameter (points, expected) = [
            ([ (1, 1), (5, 5), (9, 1) ], [ [ (1, 1), (5, 5), (9, 1) ] ]),
            ([ (1, 5), (15, 5), (15, 8), (1, 8) ], [ [ (1, 5), (10, 5) ], [ (10, 8), (1, 8) ] ]),
            ([ (1, 1), (2, 2), None, (3, 3), (4, 4) ], [ [ (1, 1), (2, 2) ], [ (3, 3), (4, 4) ] ]),
            ([ (1, 1), None, (3, 3), None, (5, 5), (6, 6) ], [ [ (5, 5), (6, 6) ] ]),
            ([ (20, 20), (30, 30) ], [ ]),
            ([ (1, 1) ], [ ]),
            ([ ], [ ]),
        ]

        assert eval graph_tests.close(graph.clip_polyline(points, graph_tests.BOX), expected)

    testcase split_dashes:
        description "A dashed line draws and skips the lengths of its pattern, and a dash follows the line around a corner."
        parameter (points, pattern, expected) = [
            ([ (0, 0), (10, 0) ], (2, 3), [ [ (0, 0), (2, 0) ], [ (5, 0), (7, 0) ] ]),
            ([ (0, 0), (3, 0), (3, 3) ], (4, 2), [ [ (0, 0), (3, 0), (3, 1) ] ]),
            # A pattern with an odd number of lengths is repeated, so 2 on is followed by 2 off.
            ([ (0, 0), (10, 0) ], (2,), [ [ (0, 0), (2, 0) ], [ (4, 0), (6, 0) ], [ (8, 0), (10, 0) ] ]),
            # Lengths under a pixel are treated as a pixel, so the number of dashes is limited.
            ([ (0, 0), (4, 0) ], (0.01, 0.01), [ [ (0, 0), (1, 0) ], [ (2, 0), (3, 0) ] ]),
        ]

        assert eval graph_tests.close(graph.split_dashes(points, pattern), expected)

    testcase split_dashes_length:
        description "The dashes of a line that turns many corners cover the drawn share of its length."

        $ zigzag = [ (i * 7.0, 13.0 * (i % 2)) for i in range(40) ]
        $ whole = graph_tests.find_length([ zigzag ])
        $ dashes = graph.split_dashes(zigzag, (6, 4))

        # Six of every ten pixels are drawn, give or take the dash the line ends in.
        assert eval abs(graph_tests.find_length(dashes) - whole * 0.6) <= 6
        assert eval all(len(i) >= 2 for i in dashes)

    testcase clamp_rect:
        description "A bar is cut down to the part of it that is inside the plot, and dropped if no part is."
        parameter (corners, expected) = [
            ((-5, 2, 5, 8), (0, 2, 5, 6)),
            ((5, 8, -5, 2), (0, 2, 5, 6)),
            ((20, 20, 30, 30), None),
            ((2, 5, 4, 5), None),
        ]

        assert eval graph.clamp_rect(*corners, rect=graph_tests.BOX) == expected

    testcase layout_bars:
        description "Bars of different series are side by side, bars with the same stack are stacked away from zero, and missing bars are left out."
        parameter (bars, expected) = [
            (
                [ ([ 0, 1 ], [ 1, 2 ], 0.8, None), ([ 0, 1 ], [ 3, None ], 0.8, None) ],
                [ (0, -0.4, 0.0, 0, 1), (0, 0.6, 1.0, 0, 2), (1, 0.0, 0.4, 0, 3) ],
            ),
            (
                [ ([ 0 ], [ 2 ], 1.0, "a"), ([ 0 ], [ 3 ], 1.0, "a"), ([ 0 ], [ -1 ], 1.0, "a"), ([ 0 ], [ -2 ], 1.0, "a") ],
                [ (0, -0.5, 0.5, 0, 2), (1, -0.5, 0.5, 2, 5), (2, -0.5, 0.5, 0, -1), (3, -0.5, 0.5, -1, -3) ],
            ),
            # A narrower series is in the middle of its share of the widest series's width.
            (
                [ ([ 0 ], [ 1 ], 0.2, None), ([ 0 ], [ 1 ], 0.8, None) ],
                [ (0, -0.25, -0.15, 0, 1), (1, 0.0, 0.4, 0, 1) ],
            ),
            # Bars of different widths in one stack are centered on each other.
            (
                [ ([ 0 ], [ 1 ], 1.0, "a"), ([ 0 ], [ 1 ], 0.5, "a") ],
                [ (0, -0.5, 0.5, 0, 1), (1, -0.25, 0.25, 1, 2) ],
            ),
            # Two stacks and a series that isn't stacked share the width three ways.
            (
                [ ([ 0 ], [ 1 ], 0.6, "a"), ([ 0 ], [ 1 ], 0.6, "b"), ([ 0 ], [ 1 ], 0.6, "a"), ([ 0 ], [ 1 ], 0.6, None) ],
                [ (0, -0.3, -0.1, 0, 1), (1, -0.1, 0.1, 0, 1), (2, -0.3, -0.1, 1, 2), (3, 0.1, 0.3, 0, 1) ],
            ),
        ]

        assert eval graph_tests.close(graph.layout_bars(bars, 1.0), expected)

    testcase bar_step:
        description "The step between bars is the least distance between two of their positions."

        assert eval graph.find_bar_step([ ([ 0, 2, 5 ], None, 0.8, None), ([ 9 ], None, 0.8, None) ], 1.0) == 2
        assert eval graph.find_bar_step([ ([ 4 ], None, 0.8, None), ([ 4 ], None, 0.8, None) ], 7.0) == 7.0

    testcase layout_fill:
        description "The area between a line and the baseline is filled inside the plot only, and not across gaps."
        parameter (points, area) = [
            ([ (0, 2), (10, 2) ], 30),
            # Half of this line is on each side of the baseline.
            ([ (0, 0), (10, 10) ], 25),
            # The line is wider than the box, and is cut off at its sides.
            ([ (-10, 2), (20, 2) ], 30),
            ([ (-1e20, 2), (20, 2) ], 30),
            ([ (1e30, 2), (-1e20, 2) ], 30),
            # This reaches the left of the box at a height of 4.5, on its way from very far away.
            ([ (-1e30, -1e29), (5, 5) ], 1.25),
            # This drops from the baseline at the right of the box to very far below it, at once.
            ([ (10, 5), (0, 1e30) ], 50),
            ([ (0, 1e30), (10, 5) ], 50),
            # This comes from so far above the box that it is above it all the way across.
            ([ (0, -1e30), (10, 5) ], 50),
            # The line is above the box, so the fill reaches the top of the box.
            ([ (0, -20), (10, -20) ], 50),
            ([ (-10, -15), (10, 5) ], 50 - 12.5),
            ([ (0, 2), None, (10, 2) ], 0),
            # A vertical line has nothing under it.
            ([ (3, 2), (3, 9) ], 0),
        ]

        $ triangles = graph.layout_fill(points, 5, graph_tests.BOX)
        assert eval graph_tests.close(graph_tests.find_area(triangles), area)
        assert eval graph_tests.is_inside(triangles, graph_tests.BOX)

    testcase layout_fill_splits:
        description "No triangle of a fill crosses the baseline, so a line that crosses it doesn't make a shape that crosses itself."

        $ triangles = graph.layout_fill([ (0, 0), (10, 10), (0, 3), (10, 8) ], 5, graph_tests.BOX)
        $ groups = [ triangles[i:i + 3] for i in range(0, len(triangles), 3) ]
        assert eval len(groups) >= 6
        assert eval all(all(y <= 5 + 1e-9 for _x, y in i) or all(y >= 5 - 1e-9 for _x, y in i) for i in groups)

    testcase layout_pie:
        description "Slices start where pyplot starts them and go the way it does, in the clockwise angles Canvas uses."
        parameter (args, expected) = [
            # The first slice goes counterclockwise from the top, so it is the left half.
            (([ 1, 1 ],), ((-270, -90), (-450, -270))),
            (([ 1, 1 ], 90, False), ((-90, 90), (90, 270))),
            (([ 1, 3 ], 0), ((-90, 0), (-360, -90))),
            (([ 1, 0, 1 ], 0), ((-180, 0), (-180, -180), (-360, -180))),
            (([ 5 ], 0), ((-360, 0),)),
            (([ 0, 0 ],), ()),
            (([ ],), ()),
        ]

        assert eval graph_tests.close(graph.layout_pie(*args), expected)

    testcase layout_sector:
        description "A slice of a donut is a polygon between its two radii, and is in two pieces when it goes more than halfway around."

        $ quarter = graph.layout_sector((0, 0), 5, 10, 0, 90)
        assert eval len(quarter) == 1
        assert eval graph_tests.close(quarter[0][0], (10, 0))
        assert eval any(graph_tests.close(i, (0, 10)) for i in quarter[0])
        assert eval any(graph_tests.close(i, (0, 5)) for i in quarter[0])
        assert eval all(4.999 <= graph_tests.math.hypot(x, y) <= 10.001 and x >= -1e-6 and y >= -1e-6 for x, y in quarter[0])

        assert eval len(graph.layout_sector((0, 0), 5, 10, 0, 270)) == 2
        assert eval len(graph.layout_sector((0, 0), 5, 10, 0, 360)) == 2
        assert eval graph.layout_sector((0, 0), 5, 10, 30, 30) == [ ]

    testcase layout_radar:
        description "The first spoke points up and the rest follow clockwise, and a value outside the limits is drawn at the limit."

        $ points = graph.layout_radar([ 10, 5, 10, 20, 0, -5 ], 0, 10, (100, 100), 50)
        $ spokes4 = graph.layout_radar([ 10, 5, 10, 20 ], 0, 10, (100, 100), 50)
        assert eval graph_tests.close(spokes4, [ (100, 50), (125, 100), (100, 150), (50, 100) ])
        assert eval graph_tests.close(points[4], (100, 100))
        assert eval graph_tests.close(points[5], (100, 100))

    testcase thin_labels:
        description "Tick labels that would overlap are thinned to every second one, or every third, and so on."
        parameter (sizes, gap, expected) = [
            ([ 8, 8, 8, 8 ], 1, [ 0, 1, 2, 3 ]),
            ([ 12, 12, 12, 12 ], 1, [ 0, 2 ]),
            ([ 8, 8, 8, 8 ], 3, [ 0, 2 ]),
            ([ 100, 100, 100, 100 ], 1, [ 0 ]),
        ]

        assert eval graph.thin_labels([ 0, 10, 20, 30 ], sizes, gap) == expected
        assert eval graph.thin_labels([ ], [ ], 1) == [ ]

    ###########################################################################
    # Layout.

    testcase layout_margins:
        description "The plot is what's left of the graph after the padding and the text around it."
        parameter (sizes, plot) = [
            ({ }, (10, 10, 190, 90)),
            ({ "title" : (50, 20) }, (10, 38, 190, 90)),
            ({ "xticks" : [ (20, 10), (20, 10) ], "yticks" : [ (30, 10) ] }, (60, 15, 180, 70)),
            ({ "xlabel" : (40, 12), "ylabel" : (40, 12) }, (30, 10, 190, 70)),
        ]

        assert eval graph_tests.layout(200, 100, sizes)["plot"] == plot

    testcase layout_text:
        description "The title is centered at the top, and the axis labels are centered on the plot."

        $ l = graph_tests.layout(200, 100, { "title" : (50, 20), "xlabel" : (40, 12), "ylabel" : (40, 12) })
        assert eval l["title"] == (100, 10)
        assert eval l["plot"] == (30, 38, 190, 70)
        assert eval l["xlabel"] == (110, 90)
        assert eval l["ylabel"] == (16, 54)

    testcase layout_too_small:
        description "When the text leaves less than a pixel for the plot, there is no plot, and no legend or axis labels."

        $ l = graph_tests.layout(30, 30, { "yticks" : [ (30, 10) ], "xlabel" : (10, 5), "legend" : [ (5, 5) ] }, legend=("in", 1.0, 0.0))
        assert eval l["plot"] is None
        assert eval l["legend"] is None
        assert eval l["xlabel"] is None

        assert eval graph_tests.layout(200, 100, { "outer" : [ (90, 10) ] }, kind="pie")["plot"] is None

    testcase layout_legend:
        description "A legend beside or below the plot takes space from it, and one inside the plot is placed in the corner asked for."
        parameter (loc, plot, box) = [
            (("out", "right"), (10, 10, 110, 90), (118, 34, 72, 32)),
            (("out", "bottom"), (10, 10, 190, 64), (29, 72, 142, 18)),
            (("in", 1.0, 0.0), (10, 10, 190, 90), (110, 18, 72, 32)),
            (("in", 0.0, 1.0), (10, 10, 190, 90), (18, 50, 72, 32)),
            (("in", 0.5, 0.5), (10, 10, 190, 90), (64, 34, 72, 32)),
        ]

        $ l = graph_tests.layout(200, 100, { "legend" : [ (40, 10), (30, 10) ] }, legend=loc)
        assert eval l["plot"] == plot
        assert eval l["legend"]["box"] == box

    testcase layout_legend_too_big:
        description "A legend that doesn't fit inside the plot isn't drawn, and the plot is."

        $ l = graph_tests.layout(200, 100, { "legend" : [ (170, 10) ] }, legend=("in", 1.0, 0.0))
        assert eval l["plot"] == (10, 10, 190, 90)
        assert eval l["legend"] is None

        $ l = graph_tests.layout(200, 100, { "legend" : [ (20, 10) ] * 6 }, legend=("in", 0.0, 1.0))
        assert eval l["legend"] is None

    testcase layout_legend_outside_too_big:
        description "A legend beside or below the plot that is bigger than the graph isn't drawn, and the plot gets its space."
        parameter (loc, entries, fitting) = [
            # Three entries are 3 * (20 + 4 + 30) + 2 * 16 + 8 = 202 wide, and there is 180.
            (("out", "bottom"), [ (30, 10) ] * 3, [ (30, 10) ] * 2),
            # Six entries are 6 * 10 + 5 * 4 + 8 = 88 tall, and there is 80.
            (("out", "right"), [ (20, 10) ] * 6, [ (20, 10) ] * 5),
            (("out", "right"), [ (190, 10) ], [ (100, 10) ]),
        ]

        $ l = graph_tests.layout(200, 100, { "legend" : entries }, legend=loc)
        assert eval l["legend"] is None
        assert eval l["plot"] == (10, 10, 190, 90)

        # One entry less, or a smaller one, fits.
        $ l = graph_tests.layout(200, 100, { "legend" : fitting }, legend=loc)
        $ x, y, w, h = l["legend"]["box"]
        assert eval x >= 10 and y >= 10 and x + w <= 190 and y + h <= 90

    testcase layout_legend_outside_moved:
        description "A legend beside or below a plot that isn't in the middle of the graph is moved to stay inside the padding."
        parameter (loc, entries) = [
            # Wide tick labels on the y axis put the plot at the right of the graph.
            (("out", "bottom"), [ (180, 10) ]),
            # A title, tick labels, and a label on the x axis put it near the top.
            (("out", "right"), [ (20, 10) ] * 7),
        ]

        $ sizes = { "legend" : entries, "title" : (50, 10), "xlabel" : (50, 30), "xticks" : [ (10, 20) ], "yticks" : [ (60, 10) ] }
        $ l = graph_tests.layout(240, 150, sizes, legend=loc)
        assert eval l["plot"] is not None
        $ x, y, w, h = l["legend"]["box"]

        # The title is 10 tall, and has 8 below it.
        assert eval x >= 10 and y >= 28 and x + w <= 230 and y + h <= 140

    testcase layout_legend_entries:
        description "The entries of a legend are in a column inside its padding, each with its text after its swatch."

        $ l = graph_tests.layout(200, 100, { "legend" : [ (40, 10), (30, 10) ] }, legend=("out", "right"))
        assert eval l["legend"]["entries"] == [ (122, 43, 146), (122, 57, 146) ]

    testcase layout_circle:
        description "A pie or radar graph is a circle in the middle of the graph, with room for the labels around it."

        $ l = graph_tests.layout(200, 100, { "outer" : [ (20, 10) ] }, kind="pie")
        assert eval l["center"] == (100, 50)
        assert eval l["radius"] == 22

    testcase parse_loc:
        description "Legend locations are 'right', 'bottom', or a pair of words that place it inside the plot."
        parameter (loc, expected) = [
            ("right", ("out", "right")),
            ("bottom", ("out", "bottom")),
            ("upper right", ("in", 1.0, 0.0)),
            ("lower left", ("in", 0.0, 1.0)),
            ("center", ("in", 0.5, 0.5)),
            ("center left", ("in", 0.0, 0.5)),
        ]

        assert eval graph.parse_loc(loc) == expected

    ###########################################################################
    # What is drawn.

    testcase plan_gaps:
        description "A missing y value breaks the line and has no marker, and a point with gaps on both sides is only a marker."

        $ ops = graph_tests.plan(graph.Graph().plot([ 0, 1, 2, 3, 4 ], [ 1, None, 3, float("nan"), 5 ], color="#f00", marker="o"))
        assert eval graph_tests.find_ops(ops, "polyline", "#f00") == [ ]
        assert eval [ len(i[1][1]) for i in graph_tests.find_ops(ops, "stamp", "#f00") ] == [ 3 ]

        $ ops = graph_tests.plan(graph.Graph().plot([ 0, 1, 2, 3 ], [ 1, None, 3, 4 ], color="#f00"))
        assert eval [ len(i[1][0]) for i in graph_tests.find_ops(ops, "polyline", "#f00") ] == [ 2 ]

    testcase plan_missing_bars:
        description "A bar with a missing height isn't drawn."

        $ ops = graph_tests.plan(graph.Graph().bar([ "a", "b", "c" ], [ 1, None, 3 ], color="#f00"))
        assert eval len(graph_tests.find_ops(ops, "rect", "#f00")) == 2

    testcase plan_lines:
        description "A solid line is one line, a dashed one is many, and a line of one point isn't drawn."
        parameter (xs, linestyle, count) = [
            ([ 0, 1, 2 ], "-", 1),
            ([ 0, 1, 2 ], "--", None),
            ([ 0, 1, 2 ], (5, 5), None),
            ([ 0 ], "-", 0),
            ([ ], "-", 0),
        ]

        $ ops = graph_tests.plan(graph.Graph().plot(xs, xs, color="#f00", linestyle=linestyle))
        $ lines = graph_tests.find_ops(ops, "polyline", "#f00")
        assert eval ((len(lines) > 5) if count is None else (len(lines) == count))
        assert eval graph_tests.is_well_formed(ops)

    testcase plan_clipped:
        description "Data outside the limits isn't drawn outside the plot: lines, fills, and bars are cut off, and markers are left out."

        $ th = graph.Theme(plot_background="#123", bar_outline_width=0)
        $ g = graph.Graph(theme=th).xlim(2, 8).ylim(0, 60)
        $ g.plot([ 0, 5, 10 ], [ 0, 100, 0 ], color="#f00", marker="o", fill=0.5)
        $ g.bar([ 1, 5, 13 ], [ 500, -500, 30 ], color="#0f0", width=1.0)
        $ ops = graph_tests.plan(g)
        $ rect = graph_tests.find_plot_rect(ops, "#123")

        # The line crosses the plot on its way up and on its way down, and its only points are outside the limits.
        assert eval len(graph_tests.find_ops(ops, "polyline", "#f00")) == 2
        assert eval graph_tests.find_ops(ops, "stamp") == [ ]
        assert eval len(graph_tests.find_ops(ops, "triangles")) == 1
        assert eval graph_tests.is_inside(graph_tests.find_points(graph_tests.find_ops(ops, "polyline", "#f00")), rect)
        assert eval graph_tests.is_inside(graph_tests.find_points(graph_tests.find_ops(ops, "triangles")), rect)

        # The bar at 1 covers 2 to 3 of the 6 units shown and is cut off at the top, the one at 5 is below the plot,
        # and the one at 13 is to the right of it.
        $ bars = [ i[1] for i in graph_tests.find_ops(ops, "rect", "#0f0") ]
        assert eval len(bars) == 1
        assert eval graph_tests.close(bars[0], (rect[0], rect[1], (rect[2] - rect[0]) / 6.0, rect[3] - rect[1]))

    testcase plan_huge:
        description "Data far outside the limits can still be drawn, as nothing far outside the plot is given to Canvas."

        $ g = graph.Graph().plot([ -1e30, 0, 1, 1e30 ], [ 1e30, 0, 1, -1e30 ], marker="o", fill=0.5).bar([ 0, 1e25 ], [ 1e25, 1 ]).xlim(0, 1).ylim(0, 1)
        $ ops = graph_tests.plan(g)
        assert eval graph_tests.is_well_formed(ops)
        assert eval graph_tests.is_inside(graph_tests.find_points(ops), (0, 0, 400, 300))
        assert eval graph_tests.render(g) is not None

    testcase plan_huge_values:
        description "A graph of very large, very small, or equal values can be drawn."
        parameter values = [
            [ 1e16, 1e16 ],
            [ 1e100, -1e100 ],
            [ 0, 1e-18 ],
            [ 0, 1e-310 ],
            [ 1e17 ],
        ]

        $ g = graph.Graph().plot(values, values, marker="o", fill=0.5, linestyle="--").bar(values, values)
        $ ops = graph_tests.plan(g)
        assert eval graph_tests.is_well_formed(ops)
        assert eval graph_tests.is_inside(graph_tests.find_points(ops), (0, 0, 400, 300))
        assert eval sum(len(i[1][1]) for i in graph_tests.find_ops(ops, "stamp")) == len(values)
        assert eval graph_tests.render(g) is not None

    testcase plan_dashes_bounded:
        description "A dashed line to a point that is very far away has only the dashes that are inside the plot."

        $ g = graph.Graph().plot([ -1e30, 1e12 ], [ 0.5, 0.5 ], linestyle="--").xlim(0, 1).ylim(0, 1)
        $ ops = graph_tests.plan(g)
        assert eval 5 <= len(graph_tests.find_ops(ops, "polyline", graph.default_theme.palette[0])) <= 400
        assert eval graph_tests.is_inside(graph_tests.find_points(ops), (0, 0, 400, 300))

    testcase plan_label_bars:
        description "Bars on an axis of strings are as wide as one string's share of the axis, even when other strings have no bars."

        $ th = graph.Theme(plot_background="#00f")
        $ g = graph.Graph(theme=th).plot([ "a", "b", "c" ], [ 1, 2, 3 ]).bar([ "a", "c" ], [ 2, 2 ], width=1.0, color="#f00")
        $ ops = graph_tests.plan(g)
        $ rect = graph_tests.find_plot_rect(ops, "#00f")
        $ bars = sorted(i[1] for i in graph_tests.find_ops(ops, "rect", "#f00"))
        assert eval len(bars) == 2
        assert eval all(graph_tests.close(i[2], (rect[2] - rect[0]) / 3.0) for i in bars)

    testcase plan_no_size_markers:
        description "A marker with a size of 0 isn't drawn."

        $ ops = graph_tests.plan(graph.Graph().plot([ 1, 2 ], marker="o", markersize=0, label="a").scatter([ 1, 2 ], [ 1, 2 ], size=[ 0, 4 ]).legend())
        assert eval [ i[1][0][1] for i in graph_tests.find_ops(ops, "stamp") if i[1][0][1] <= 0 ] == [ ]
        assert eval sum(len(i[1][1]) for i in graph_tests.find_ops(ops, "stamp")) == 1

        $ ops = graph_tests.plan(graph.Graph().radar([ "a", "b", "c" ], [ 1, 2, 3 ], marker="o", label="a").legend(), 400, 300)
        assert eval len(graph_tests.find_ops(ops, "stamp")) == 2
        $ th = graph.Theme(markersize=0)
        $ ops = graph_tests.plan(graph.Graph(theme=th).radar([ "a", "b", "c" ], [ 1, 2, 3 ], marker="o", label="a").legend(), 400, 300)
        assert eval graph_tests.find_ops(ops, "stamp") == [ ]

    testcase plan_scatter_sizes:
        description "Markers of each size are drawn together, and a marker without a y value isn't drawn."

        $ ops = graph_tests.plan(graph.Graph().scatter([ 1, 2, 3, 4 ], [ 1, 2, 3, None ], size=[ 5, 9, 5, 9 ], marker="s"))
        assert eval sorted((i[1][0], len(i[1][1])) for i in graph_tests.find_ops(ops, "stamp")) == [ (("s", 5.0), 2), (("s", 9.0), 1) ]

    testcase plan_pie:
        description "A pie has a filled slice for each value that isn't zero, and none when the values add up to zero."
        parameter (values, slices) = [ ([ 3, 1 ], 2), ([ 3, 0, 1 ], 2), ([ 5 ], 1), ([ 0, 0 ], 0), ([ ], 0) ]

        $ g = graph.Graph(theme=graph.Theme(pie_outline_color=None)).pie(values, labels=[ "L%d" % i for i in range(len(values)) ]).legend()
        $ ops = graph_tests.plan(g)
        assert eval len(graph_tests.find_ops(ops, "arc")) == slices
        assert eval all(i[2]["fill"] and i[2]["close"] == "pie" for i in graph_tests.find_ops(ops, "arc"))

        # The legend still names every slice.
        assert eval [ i for i in graph_tests.find_texts(ops) if i.startswith("L") ] == [ "L%d" % i for i in range(len(values)) ]

    testcase plan_donut:
        description "A pie with a hole is made of polygons that leave the hole empty, and the percentages are written on the slices."

        $ g = graph.Graph(theme=graph.Theme(pie_outline_color=None)).pie([ 1, 3 ], hole=0.5, fmt="{:.0f}%")
        $ ops = graph_tests.plan(g, 300, 300)
        assert eval graph_tests.find_ops(ops, "arc") == [ ]

        # The larger slice goes more than halfway around, so it is two polygons.
        assert eval len(graph_tests.find_ops(ops, "polygon")) == 3

        # The radius is 138, after the padding of 12, so nothing is within 69 of the center.
        assert eval all(68.9 <= graph_tests.math.hypot(x - 150, y - 150) <= 138.1 for x, y in graph_tests.find_points(ops))
        assert eval graph_tests.find_texts(ops) == [ "25%", "75%" ]

    testcase plan_pie_labels:
        description "The labels of a pie are around it, or in the legend when there is one, but not both."

        $ ops = graph_tests.plan(graph.Graph().pie([ 1, 1 ], labels=[ "Left", "Right" ]))
        $ texts = { i[1][0] : i for i in ops if i[0] == "text" }
        assert eval sorted(texts) == [ "Left", "Right" ]
        assert eval texts["Left"][1][1][0] < 200 < texts["Right"][1][1][0]

        $ ops = graph_tests.plan(graph.Graph().pie([ 1, 1 ], labels=[ "Left", "Right" ]).legend("right"))
        assert eval graph_tests.find_texts(ops) == [ "Left", "Right" ]
        assert eval all(i[1][1][0] > 200 for i in ops if i[0] == "text")

    testcase plan_radar:
        description "A radar plot draws each series as a closed line around a filled polygon, and names its spokes and rings."

        $ g = graph.Graph().radar([ "A", "B", "C" ], [ 1, 2, 3 ], color="#f00").radar([ "A", "B", "C" ], [ 3, 0, 9 ], color="#0f0", fill=0).ylim(0, 4)
        $ ops = graph_tests.plan(g)
        assert eval len(graph_tests.find_ops(ops, "polygon")) == 1
        assert eval [ (len(i[1][0]), i[2]["closed"]) for i in graph_tests.find_ops(ops, "polyline", "#f00") ] == [ (3, True) ]
        assert eval [ i for i in graph_tests.find_texts(ops) if i in "ABC" ] == [ "A", "B", "C" ]
        assert eval "4" in graph_tests.find_texts(ops)

        # The 9 is past the limit of 4, and is drawn at the limit, on the outer ring.
        $ outer = max(graph_tests.math.hypot(x - 200, y - 150) for x, y in graph_tests.find_points(ops))
        $ third = graph_tests.find_ops(ops, "polyline", "#0f0")[0][1][0][2]
        assert eval graph_tests.close(graph_tests.math.hypot(third[0] - 200, third[1] - 150), outer)

    testcase plan_text:
        description "The title, axis labels, tick labels, and legend entries of a graph are drawn."

        $ g = graph.Graph(title="The Title", xlabel="The X", ylabel="The Y").plot([ "a", "b" ], [ 0, 10 ], label="Series").plot([ "a", "b" ], [ 5, 5 ])
        $ texts = graph_tests.find_texts(graph_tests.plan(g))
        assert eval all(i in texts for i in [ "The Title", "The X", "The Y", "a", "b", "0", "10" ])
        assert eval "Series" not in texts

        $ texts = graph_tests.find_texts(graph_tests.plan(g.legend()))
        assert eval "Series" in texts

        $ texts = graph_tests.find_texts(graph_tests.plan(g.legend(show=False).title(None)))
        assert eval "Series" not in texts and "The Title" not in texts

    testcase plan_ticks:
        description "xticks and yticks replace the automatic ticks, with labels from a list, a function, or a format."

        $ g = graph.Graph().plot([ 0, 10 ], [ 0, 100 ])
        $ g.xticks([ 0, 5, 10, 50 ], labels=lambda v: "<%d>" % v).yticks(fmt="{:.0f} gp")
        $ texts = graph_tests.find_texts(graph_tests.plan(g))
        assert eval [ i for i in texts if i.startswith("<") ] == [ "<0>", "<5>", "<10>" ]
        assert eval "100 gp" in texts and "100" not in texts

        $ texts = graph_tests.find_texts(graph_tests.plan(g.xticks([ 2, 4 ], labels=[ "two", "four" ]).yticks()))
        assert eval "two" in texts and "four" in texts and "<5>" not in texts and "100" in texts

    testcase plan_time:
        description "Dates on an axis get ticks on round dates, and limits and ticks can be given as dates."

        $ date = graph_tests.datetime.date
        $ g = graph.Graph().plot([ date(2020, 3, 1), date(2024, 9, 1) ], [ 1, 2 ])
        $ texts = graph_tests.find_texts(graph_tests.plan(g))
        assert eval [ i for i in texts if i.startswith("20") ] == [ "2021", "2022", "2023", "2024" ]

        $ texts = graph_tests.find_texts(graph_tests.plan(g.xlim(date(2022, 1, 1), date(2022, 3, 1)).xticks([ date(2022, 2, 1), date(2023, 2, 1) ], fmt="%d/%m/%y")))
        assert eval [ i for i in texts if "/" in i ] == [ "01/02/22" ]

    testcase plan_thinned:
        description "On a narrow graph, tick labels that would overlap are left out, but every tick is still marked."

        $ names = [ "Category %d" % i for i in range(8) ]
        $ ops = graph_tests.plan(graph.Graph(theme=graph.Theme(show_grid=False, spines=())).plot(names, range(8), linewidth=0), 400, 300)
        $ shown = [ i for i in graph_tests.find_texts(ops) if i.startswith("Category") ]
        assert eval shown == [ "Category 0", "Category 3", "Category 6" ]

        # With no grid, axes, or line, the lines that are left are the tick marks: 8 for x, and those of the y axis.
        $ marks = [ i for i in graph_tests.find_ops(ops, "polyline") if i[1][0][0][0] == i[1][0][1][0] ]
        assert eval len(marks) == 8

    testcase plan_empty:
        description "A graph with nothing on it draws its title and empty axes from 0 to 1."

        $ ops = graph_tests.plan(graph.Graph(title="Nothing"))
        $ texts = graph_tests.find_texts(ops)
        assert eval "Nothing" in texts and "0.0" in texts and "1.0" in texts
        assert eval graph_tests.is_well_formed(ops)

    testcase plan_tiny:
        description "A graph too small for its plot draws only its background and title."

        $ ops = graph_tests.plan(graph.Graph(title="T", theme=graph.Theme(background="#123")).plot([ 1, 2 ], [ 1, 2 ], label="x").legend(), 30, 40)
        assert eval [ i[0] for i in ops ] == [ "rect", "text" ]

    testcase plan_demo:
        description "Everything the demo's graphs draw can be drawn by Canvas, at the size the demo uses and at a very small one."
        parameter page = [ "Lines", "Scatter", "Bars", "Pie", "Radar", "Time", "Labels", "Limits", "Themes", "Sizes" ]
        parameter size = [ (590, 560), (120, 90), (3, 3) ]

        assert eval all(graph_tests.is_well_formed(graph_tests.plan(g, *size)) for g in graph_demo.graphs[page])
        assert eval all(graph_tests.is_inside(graph_tests.find_points(graph_tests.plan(g, *size)), (-20, -20, size[0] + 20, size[1] + 20)) for g in graph_demo.graphs[page])

    ###########################################################################
    # Themes.

    testcase theme_text:
        description "Text takes its font, size, and color from the theme, and from style.default where the theme doesn't say."

        $ title = [ i for i in graph_tests.plan(graph.Graph(title="T")) if i[0] == "text" and i[1][0] == "T" ][0][2]
        assert eval (title["font"], title["size"], Color(title["color"])) == (style.default.font, style.default.size, Color(style.default.color))

        $ th = graph.Theme(font="DejaVuSans-Bold.ttf", text_size=40, text_color="#f00", tick_properties={ "color" : "#0f0", "size" : 9 }, title_properties={ "italic" : True })
        $ texts = { i[1][0] : i[2] for i in graph_tests.plan(graph.Graph(title="T", xlabel="X", theme=th).plot([ "a" ], [ 1 ])) if i[0] == "text" }
        assert eval (texts["T"]["font"], texts["T"]["size"], texts["T"]["color"], texts["T"]["italic"]) == ("DejaVuSans-Bold.ttf", 40, Color("#f00"), True)
        assert eval (texts["X"]["size"], texts["X"]["color"]) == (32, Color("#f00"))
        assert eval (texts["a"]["size"], texts["a"]["color"]) == (9, "#0f0")
        assert eval all(i["substitute"] is False for i in texts.values())

    testcase theme_colors:
        description "Series without a color take the palette's colors in turn, and a pie takes one for each slice."

        $ th = graph.Theme(palette=[ "#f00", "#0f0" ], background="#00f", pie_outline_color=None)
        $ ops = graph_tests.plan(graph.Graph(theme=th).plot([ 1, 2 ], [ 1, 2 ]).plot([ 1, 2 ], [ 2, 1 ]).plot([ 1, 2 ], [ 3, 3 ], color="#123").plot([ 1, 2 ], [ 0, 0 ]))
        assert eval [ len(graph_tests.find_ops(ops, "polyline", i)) for i in ("#f00", "#0f0", "#123") ] == [ 1, 2, 1 ]
        assert eval ops[0] == ("rect", (0, 0, 400, 300), { "a_color" : Color("#00f") })

        $ ops = graph_tests.plan(graph.Graph(theme=th).pie([ 1, 1, 1 ]))
        assert eval [ i[2]["a_color"] for i in graph_tests.find_ops(ops, "arc") ] == [ Color("#f00"), Color("#0f0"), Color("#f00") ]

    testcase theme_default:
        description "A graph that isn't given a theme uses graph.default_theme as it is when the graph is drawn, even if that is set after the graph is made, and is drawn again when it changes."

        $ old = graph.default_theme
        $ g = graph.Graph().plot([ 1, 2 ], [ 1, 2 ])
        $ canvas = graph_tests.render(g)
        $ graph.default_theme = graph.Theme(palette=[ "#f00" ])
        assert eval len(graph_tests.find_ops(graph_tests.plan(g), "polyline", "#f00")) == 1
        assert eval graph_tests.render(g) is not canvas

        # A graph that was given a theme keeps it.
        $ given = graph.Graph(theme=old).plot([ 1, 2 ], [ 1, 2 ])
        assert eval graph_tests.find_ops(graph_tests.plan(given), "polyline", "#f00") == [ ]

        $ graph.default_theme = "red"
        assert eval graph_tests.raises(ValueError, lambda: graph_tests.plan(g))
        $ graph.default_theme = old

    testcase theme_fixed:
        description "A theme can't be changed, by assignment or through the palette or dicts it was made from, and copy changes only what it's given."

        $ palette = [ "#f00", "#0f0" ]
        $ properties = { "size" : 50 }
        $ outlines = [ (1, "#000", 0, 0) ]
        $ th = graph.Theme(palette=palette, title_properties=properties, tick_properties={ "outlines" : outlines }, padding=3)
        $ palette.append("#00f")
        $ properties["size"] = 99
        $ outlines.append((2, "#fff", 0, 0))
        assert eval th.palette == (Color("#f00"), Color("#0f0"))
        assert eval th.get_text_properties("title", ("f.ttf", 20, "#fff"))["size"] == 50
        assert eval th.get_text_properties("tick", ("f.ttf", 20, "#fff"))["outlines"] == ((1, "#000", 0, 0),)

        # Text with those outlines can be drawn.
        assert eval graph_tests.render(graph.Graph(theme=th).plot([ 1, 2 ])) is not None

        # A theme that was saved before a property was added to graph.Theme gets that property's default.
        $ state = dict(th.__dict__)
        $ del state["markersize"]
        $ old = graph.Theme.__new__(graph.Theme)
        $ old.__setstate__(state)
        assert eval (old.markersize, old.padding) == (graph.default_theme.markersize, 3)

        assert eval graph_tests.raises(AttributeError, setattr, th, "padding", 5)
        assert eval graph_tests.raises(AttributeError, delattr, th, "padding")
        assert eval graph_tests.raises(TypeError, lambda: graph.Theme(colour="#fff"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(palette=[ ]))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(grid_linestyle="~"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(padding="wide"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(linewidth=-1))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(text_size=0))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(text_color="no such color"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Theme(spines=("north",)))

        $ changed = th.copy(spacing=1)
        assert eval (changed.padding, changed.spacing, changed.palette) == (3, 1, th.palette)
        assert eval (th.padding, th.spacing) == (3, 8.0)

    ###########################################################################
    # Bad input.

    testcase bad_input:
        description "A call with bad arguments raises ValueError, and leaves the graph as it was."
        parameter call = [
            'g.plot([ 1, 2 ], [ 1 ])',
            'g.plot([ 1, "a" ], [ 1, 2 ])',
            'g.plot([ None, 1 ], [ 1, 2 ])',
            'g.plot([ float("inf"), 1 ], [ 1, 2 ])',
            'g.plot([ 1, 2 ], [ float("-inf"), 1 ])',
            'g.plot([ 1e200, 2 ], [ 1, 2 ])',
            'g.bar([ 1, 2 ], [ 1, -1e200 ])',
            'g.xlim(0, 1e200)',
            'g.yticks([ 1e200 ])',
            'g.yticks(fmt="{:d}")',
            'g.xticks(fmt="{")',
            'g.xticks(fmt="{name}")',
            'g.plot([ 1, 2 ], [ 1, 2 ], linestyle="~")',
            'g.plot([ 1, 2 ], [ 1, 2 ], linestyle=(4, 0))',
            'g.plot([ 1, 2 ], [ 1, 2 ], marker="?")',
            'g.plot([ 1, 2 ], [ 1, 2 ], color="no such color")',
            'g.plot([ 1, 2 ], [ 1, 2 ], linewidth=-1)',
            'g.plot([ 1, 2 ], [ 1, 2 ], fill=2)',
            'g.plot([ 1, 2 ], [ 1, 2 ], label=5)',
            'g.scatter([ 1, 2 ], [ 1, 2 ], size=[ 1 ])',
            'g.scatter([ 1, 2 ], [ 1, 2 ], marker=None)',
            'g.bar([ 1, 2 ], [ "a", "b" ])',
            'g.bar([ 1, 2 ], [ 1, 2 ], width=0)',
            'g.bar([ 1, 2 ], [ 1, 2 ], width=1.5)',
            'g.bar([ 1, 2 ], [ 1, 2 ], stack=[ ])',
            'g.pie([ 1, -1 ])',
            'g.pie([ 1, None ])',
            'g.pie([ 1, "a" ])',
            'g.pie([ 1, 2 ], labels=[ "a" ])',
            'g.pie([ 1, 2 ], explode=[ 0.1 ])',
            'g.pie([ 1, 2 ], hole=1.5)',
            'g.pie([ 1, 2 ], fmt="{} {}")',
            'g.pie([ 1, 2 ], colors=[ ])',
            'g.radar([ "a", "b" ], [ 1, 2 ])',
            'g.radar([ "a", "b", "c" ], [ 1, None, 2 ])',
            'g.radar([ "a", "b", "c" ], [ 1, 2 ])',
            'g.xlim(5, 1)',
            'g.xlim(3, 3)',
            'g.ylim(float("nan"), 1)',
            'g.ylim("a", "b")',
            'g.xticks(labels=[ "a" ])',
            'g.xticks([ 1, 2 ], labels=[ "a" ])',
            'g.xticks([ 1, None ])',
            'g.yticks([ 1, 2 ], labels=[ 1, 2 ])',
            'g.yticks(fmt=5)',
            'g.legend("nowhere")',
            'g.grid(True, axis="z")',
            'g.title(5)',
        ]

        $ g = graph.Graph(title="T")
        $ before = graph_tests.plan(g)
        assert eval graph_tests.raises(ValueError, graph_tests.run, call, g)
        assert eval g.kind is None
        assert eval graph_tests.plan(g) == before

    testcase limits_by_kind:
        description "Limits that are too close together for the values an axis has, or comes to have, are accepted, and the graph is drawn with them moved apart."

        $ dt = graph_tests.datetime.datetime
        $ times = [ dt(2026, 1, 1), dt(2026, 1, 1, 0, 0, 1) ]
        $ start = graph_tests.seconds(2026, 1, 1)

        # Half a second is enough on an axis of times, and a ten-thousandth isn't.
        $ g = graph.Graph().plot(times, [ 1, 2 ])
        assert eval g.xlim(start, start + 0.5) is g
        assert eval graph_tests.render(g) is not None
        assert eval g.xlim(start, start + 0.0001) is g
        assert eval graph_tests.render(g) is not None

        # Limits given as times, before the axis has any values.
        $ g = graph.Graph().xlim(dt(2026, 1, 1), dt(2026, 1, 1, 0, 0, 0, 100))
        assert eval graph_tests.render(g) is not None

        # Limits that suit numbers and not times, with times added afterwards.
        $ g = graph.Graph().xlim(0, 0.001)
        assert eval g.plot(times, [ 1, 2 ]) is g
        assert eval graph_tests.render(g) is not None

        # Limits that suit times and not numbers, with numbers added afterwards.
        $ g = graph.Graph().ylim(dt(2026, 1, 1), dt(2026, 1, 1, 0, 0, 1))
        assert eval g.plot([ 1, 2 ], [ 3, 4 ]) is g
        assert eval graph_tests.render(g) is not None

        $ g = graph.Graph().ylim(dt(2026, 1, 1), dt(2026, 1, 1, 0, 0, 1))
        assert eval g.radar([ "a", "b", "c" ], [ 1, 2, 3 ]) is g
        assert eval graph_tests.render(g) is not None

    testcase format_by_kind:
        description "A format for ticks is checked as a format for numbers, except on an axis of times, where it is a strftime format."

        $ dt = graph_tests.datetime.datetime
        assert eval graph_tests.raises(ValueError, lambda: graph.Graph().xticks(fmt="{0.real.x}"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Graph().xticks(fmt="{0[0]}"))
        assert eval graph_tests.raises(ValueError, lambda: graph.Graph().xticks(fmt="{%H}"))

        # The braces here are a text tag, and so the tick can be drawn.
        $ g = graph.Graph().plot([ dt(2026, 1, 1, 6), dt(2026, 1, 1, 18) ], [ 1, 2 ]).xticks([ dt(2026, 1, 1, 12) ], fmt="{b}%H{/b}")
        assert eval "{b}12{/b}" in graph_tests.find_texts(graph_tests.plan(g))
        assert eval graph_tests.render(g) is not None
        assert eval graph_tests.raises(ValueError, lambda: g.yticks(fmt="{%H}"))

    testcase bad_kind:
        description "A pie or radar graph can't be mixed with anything else, a graph has one pie, and every radar series has the same spokes."
        parameter (first, second) = [
            ('g.plot([ 1 ], [ 1 ])', 'g.pie([ 1 ])'),
            ('g.bar([ 1 ], [ 1 ])', 'g.radar([ "a", "b", "c" ], [ 1, 2, 3 ])'),
            ('g.pie([ 1 ])', 'g.scatter([ 1 ], [ 1 ])'),
            ('g.pie([ 1 ])', 'g.pie([ 1 ])'),
            ('g.pie([ 1 ])', 'g.radar([ "a", "b", "c" ], [ 1, 2, 3 ])'),
            ('g.radar([ "a", "b", "c" ], [ 1, 2, 3 ])', 'g.plot([ 1 ], [ 1 ])'),
            ('g.radar([ "a", "b", "c" ], [ 1, 2, 3 ])', 'g.radar([ "a", "c", "b" ], [ 1, 2, 3 ])'),
            # The kinds of the values on an axis can't be mixed between series, either.
            ('g.plot([ 1 ], [ 1 ])', 'g.plot([ "a" ], [ 1 ])'),
            ('g.plot([ "a" ], [ 1 ])', 'g.bar([ __import__("datetime").date(2026, 1, 1) ], [ 1 ])'),
            ('g.plot([ 1 ], [ 1 ])', 'g.scatter([ 1 ], [ "a" ])'),
        ]

        $ g = graph.Graph()
        $ graph_tests.run(first, g)
        $ kind = g.kind
        $ before = graph_tests.plan(g)
        assert eval graph_tests.raises(ValueError, graph_tests.run, second, g)
        assert eval g.kind == kind
        assert eval graph_tests.plan(g) == before

    testcase kinds:
        description "The kind of a graph is set by the first thing added to it."

        assert eval graph.Graph().kind is None
        assert eval graph.Graph().plot([ 1 ]).scatter([ 1 ], [ 1 ]).bar([ 1 ], [ 1 ]).kind == "cartesian"
        assert eval graph.Graph().pie([ 1 ]).kind == "pie"
        assert eval graph.Graph().radar([ "a", "b", "c" ], [ 1, 2, 3 ]).radar([ "a", "b", "c" ], [ 3, 2, 1 ]).kind == "radar"

        # A series that is empty or has no values doesn't decide the kind of an axis.
        assert eval graph.Graph().plot([ ], [ ]).plot([ 1 ], [ None ]).plot([ 2 ], [ "a" ]).kind == "cartesian"

    testcase copies_data:
        description "A graph keeps the values it was given, so changing the list afterwards doesn't change the graph."

        $ xs = [ 1, 2, 3 ]
        $ ys = [ 1, 2, 3 ]
        $ g = graph.Graph().plot(ys).scatter(xs, ys).bar(xs, ys)
        $ before = graph_tests.plan(g)
        $ ys[1] = 500
        $ ys.append(1000)
        $ xs[0] = -500
        assert eval graph_tests.plan(g) == before

    ###########################################################################
    # The canvas a graph keeps.

    testcase canvas_kept:
        description "A graph is drawn once for a size, and again when the size changes."

        $ g = graph.Graph(title="T").plot([ 1, 2, 3 ])
        assert eval g.visit() == [ ]

        $ first = graph_tests.render(g, 400, 300)
        assert eval isinstance(first, Canvas)
        assert eval first.size == (400, 300)
        assert eval graph_tests.render(g, 400, 300) is first

        $ second = graph_tests.render(g, 500, 300)
        assert eval second is not first
        assert eval second.size == (500, 300)
        assert eval g.visit() == [ second ]

    testcase canvas_fixed_size:
        description "A graph with a size of its own is drawn at that size, whatever it is offered."

        $ g = graph.Graph(size=(250, 150)).plot([ 1, 2, 3 ])
        $ first = graph_tests.render(g, 400, 300)
        assert eval first.size == (250, 150)
        assert eval graph_tests.render(g, 800, 800) is first
        assert eval g.render(800, 800, 0, 0).get_size() == (250, 150)

    testcase canvas_dropped:
        description "Changing a graph drops its canvas at once, and the graph is drawn again with the change."
        parameter change = [
            'g.plot([ 3, 2, 1 ])',
            'g.scatter([ 1 ], [ 1 ])',
            'g.bar([ 1 ], [ 1 ])',
            'g.xlim(0, 5)',
            'g.ylim(0, 5)',
            'g.xticks([ 1 ])',
            'g.yticks([ 1 ])',
            'g.title("New")',
            'g.xlabel("New")',
            'g.ylabel("New")',
            'g.legend()',
            'g.grid(False)',
        ]

        $ g = graph.Graph(title="T").plot([ 1, 2, 3 ], label="L")
        $ first = graph_tests.render(g)
        $ before = graph_tests.plan(g)
        $ graph_tests.run(change, g)
        assert eval g.visit() == [ ]
        assert eval graph_tests.plan(g) != before
        assert eval graph_tests.render(g) is not first

    testcase canvas_dropped_circles:
        description "Adding to a pie or radar graph that has been drawn drops its canvas."

        $ g = graph.Graph().radar([ "a", "b", "c" ], [ 1, 2, 3 ])
        $ first = graph_tests.render(g)
        $ g.radar([ "a", "b", "c" ], [ 3, 2, 1 ])
        assert eval g.visit() == [ ]

        $ g = graph.Graph()
        $ graph_tests.render(g)
        $ g.pie([ 1, 2 ])
        assert eval g.visit() == [ ]

    testcase canvas_not_dropped:
        description "A call that raises leaves the canvas of a graph in place."

        $ g = graph.Graph().plot([ 1, 2, 3 ])
        $ first = graph_tests.render(g)
        assert eval graph_tests.raises(ValueError, lambda: g.plot([ 1 ], [ 1, 2 ]))
        assert eval graph_tests.raises(ValueError, lambda: g.xlim(2, 1))
        assert eval g.visit() == [ first ]

    testcase canvas_failure:
        description "A graph that can't be drawn keeps no canvas, and is drawn once it has been put right."

        # An unknown text tag makes the text fail when it's laid out.
        $ g = graph.Graph(title="{nosuchtag}Broken").plot([ 1, 2, 3 ])
        assert eval graph_tests.raises(Exception, g.render, 400, 300, 0, 0)
        assert eval g.visit() == [ ]

        $ g.title("Mended")
        assert eval isinstance(graph_tests.render(g), Canvas)

    testcase canvas_failure_keeps:
        description "When a graph that has been drawn can't be drawn at a new size, it keeps the canvas it had."

        $ g = graph_tests.FailingGraph().plot([ 1, 2, 3 ])
        $ first = graph_tests.render(g, 400, 300)
        $ g.failing = True
        assert eval graph_tests.raises(RuntimeError, g.render, 500, 300, 0, 0)
        assert eval g.visit() == [ first ]

        # It is still the canvas for the size that worked.
        $ g.failing = False
        assert eval graph_tests.render(g, 400, 300) is first

    testcase canvas_tiny:
        description "A graph that is offered less than a pixel is empty, and makes no canvas."
        parameter size = [ (0, 300), (400, 0), (0.5, 0.5), (0, 0) ]

        $ g = graph.Graph(title="T").plot([ 1, 2, 3 ])
        assert eval g.render(size[0], size[1], 0, 0).get_size() == (0, 0)
        assert eval g.visit() == [ ]

        # A graph that had been drawn doesn't keep its canvas, which isn't what is showing.
        assert eval graph_tests.render(g) is not None
        assert eval g.render(size[0], size[1], 0, 0).get_size() == (0, 0)
        assert eval g.visit() == [ ]

    testcase canvas_text_size:
        description "A graph is drawn again when a preference changes the size of its text, as its margins depend on it."

        $ g = graph.Graph(title="T").plot([ 1, 2, 3 ])
        $ first = graph_tests.render(g)
        $ g.per_interact()
        assert eval g.visit() == [ first ]

        $ old = _preferences.font_size
        $ _preferences.font_size = old * 1.5
        $ g.per_interact()
        $ dropped = g.visit()
        $ second = graph_tests.render(g)
        $ _preferences.font_size = old
        assert eval dropped == [ ]
        assert eval second is not first

    testcase pickled:
        description "A graph that is saved doesn't save its canvas, and draws the same thing when it's loaded."

        $ g = graph.Graph(title="T", theme=graph.Theme(palette=[ "#f00" ])).plot([ 1, 2, 3 ], label="L", linestyle="--").bar([ 1, 2 ], [ 3, 4 ], stack="s").xlim(0, 5).xticks([ 1, 2 ], labels=lambda v: "<%d>" % v).legend("bottom")
        $ canvas = graph_tests.render(g)

        assert eval graph_tests.count_canvases([ canvas ]) == 1
        assert eval graph_tests.count_canvases(g) == 0

        $ loaded = graph_tests.pickle.loads(graph_tests.pickle.dumps(g))
        assert eval loaded.visit() == [ ]
        assert eval graph_tests.plan(loaded) == graph_tests.plan(g)
        assert eval isinstance(graph_tests.render(loaded), Canvas)
        assert eval g.visit() == [ canvas ]

    ###########################################################################
    # The mouse.

    testcase map_value:
        description "A value is mapped to a pixel along an axis, and a pixel back to its value, whichever way the axis runs."
        parameter (v, p0, p1, expected) = [ (0, 100, 300, 100), (10, 100, 300, 300), (2.5, 100, 300, 150), (2.5, 250, 50, 200), (15, 100, 300, 400) ]

        assert eval graph.map_value(v, 0, 10, p0, p1) == expected
        assert eval graph.unmap_value(expected, 0, 10, p0, p1) == v

    testcase restore_value:
        description "A position along an axis becomes a value of the kind the axis has: a float, a datetime, or the nearest string, the later of two it's halfway between."
        parameter (v, kind, categories, expected) = [
            (2, "number", (), 2.0),
            (43200, "time", (), __import__("datetime").datetime(1970, 1, 1, 12)),
            (1e18, "time", (), None),
            (-1e18, "time", (), None),
            (0.49, "label", ("a", "b", "c"), "a"),
            (0.5, "label", ("a", "b", "c"), "b"),
            (1.5, "label", ("a", "b", "c"), "c"),
            (-3, "label", ("a", "b", "c"), "a"),
            (7, "label", ("a", "b", "c"), "c"),
            (0, "label", (), None),
        ]

        assert eval graph.restore_value(v, kind, categories) == expected
        assert eval type(graph.restore_value(v, kind, categories)) is type(expected)

    testcase locate_plot:
        description "The mouse has a location when it is in the plot, with its edges, of a graph that has lines."
        parameter (x, y, inside) = [
            (100, 50, True),
            (300, 250, True),
            (200, 150, True),
            (99, 150, False),
            (301, 150, False),
            (200, 49, False),
            (200, 251, False),
        ]

        assert eval (graph.locate(graph_tests.geometry(([ 0, 10 ], [ 0, 10 ])), x, y) is not None) == inside
        assert eval graph.locate(None, x, y) is None

    testcase locate_mouse:
        description "A location has where the mouse is, and the values there."

        $ location = graph.locate(graph_tests.geometry(([ 0, 10 ], [ 0, 10 ]), ([ 0 ], [ 0 ])), 150, 100)
        assert eval location.pos == (150, 100)
        assert eval (location.x, location.y) == (2.5, 7.5)
        assert eval [ i.index for i in location.lines ] == [ 0, 1 ]
        assert eval location.lines[0].color == graph_tests.RED

    testcase locate_line:
        description "For a line, a location has the point nearest the mouse along x, and where the first segment that passes the mouse's x is."
        parameter (px, py, x, expected) = [
            # Halfway between two points, which is nearest the first, and halfway along the segment.
            ([ 0, 5, 10 ], [ 0, 10, 0 ], 150, (0, 0.0, 0.0, (100, 250), 5.0, (150, 150))),
            ([ 0, 5, 10 ], [ 0, 10, 0 ], 160, (1, 5.0, 10.0, (200, 50), 6.0, (160, 130))),
            ([ 0, 5, 10 ], [ 0, 10, 0 ], 300, (2, 10.0, 0.0, (300, 250), 0.0, (300, 250))),
            # A point with no y is never the nearest, and leaves a gap that has no segment.
            ([ 0, 5, 10 ], [ 0, None, 0 ], 190, (0, 0.0, 0.0, (100, 250), None, None)),
            ([ 0, 5, 10 ], [ 0, None, 0 ], 220, (2, 10.0, 0.0, (300, 250), None, None)),
            # A line with no points.
            ([ ], [ ], 150, (None, None, None, None, None, None)),
            ([ 0, 5 ], [ None, None ], 150, (None, None, None, None, None, None)),
            # One point, and the mouse past the ends of a line.
            ([ 5 ], [ 5 ], 200, (0, 5.0, 5.0, (200, 150), None, None)),
            ([ 2, 8 ], [ 1, 1 ], 110, (0, 2.0, 1.0, (140, 230), None, None)),
            ([ 2, 8 ], [ 1, 1 ], 290, (1, 8.0, 1.0, (260, 230), None, None)),
            # A segment straight up is where its first point is.
            ([ 5, 5 ], [ 2, 8 ], 200, (0, 5.0, 2.0, (200, 210), 2.0, (200, 210))),
            ([ 5, 5 ], [ 2, 8 ], 199, (0, 5.0, 2.0, (200, 210), None, None)),
            # A line that goes back on itself is where its first segment to pass the mouse is.
            ([ 10, 0, 5 ], [ 0, 10, 10 ], 250, (0, 10.0, 0.0, (300, 250), 2.5, (250, 200))),
            ([ 0, 10, 0 ], [ 0, 10, 5 ], 200, (0, 0.0, 0.0, (100, 250), 5.0, (200, 150))),
            # A segment from a point very far outside the limits is where its other point is, at that point.
            ([ 0, 10 ], [ 1e18, 5 ], 300, (1, 10.0, 5.0, (300, 150), 5.0, (300, 150))),
            ([ 0, 10 ], [ 5, 1e18 ], 100, (0, 0.0, 5.0, (100, 150), 5.0, (100, 150))),
            # Between two points very far outside the limits, on opposite sides, it is where the line crosses.
            ([ 0, 3 ], [ 1e18, -2e18 ], 120, (0, 0.0, 1e18, (100, 250 - 2e19), 0.0, (120, 250))),
            # A level segment is level all the way along.
            ([ 0, 10 ], [ 5, 5 ], 133, (0, 0.0, 5.0, (100, 150), 5.0, (133, 150))),
            ([ 0, 7 ], [ 0.1, 0.1 ], 160, (0, 0.0, 0.1, (100, 250 + 0.1 / 10 * -200), 0.1, (160, 250 + 0.1 / 10 * -200))),
            # Points outside the limits are where they would be drawn, outside the plot.
            ([ -10, 20 ], [ 5, 5 ], 200, (0, -10.0, 5.0, (-100, 150), 5.0, (200, 150))),
            # At a point far smaller than the one before it, the line is where that point is.
            ([ 0, 10 ], [ 1.0, 1e-17 ], 300, (1, 10.0, 1e-17, (300, 250.0), 1e-17, (300, 250.0))),
            # Between two points very far outside the limits along x as well, it is where the data puts the line.
            ([ -1e18, 1e18 ], [ -1e18, 1e18 ], 200, (0, -1e18, -1e18, (100 - 2e19, 250 + 2e19), 5.0, (200, 150))),
        ]

        $ location = graph.locate(graph_tests.geometry((px, py)), x, 150)
        assert eval graph_tests.describe(location.lines[0]) == expected

    testcase interpolate_segment:
        description "Where a segment of a line is at the mouse: at a point it is that point's own position and pixel, and between two it is worked out from the positions, and is never outside what the points have."
        parameter (a, b, x, expected) = [
            # At either point, the point's own position and pixel, which here aren't quite where the axis maps them.
            ((0, 0, 1.0, 100, 230.25), (1, 10, 1e-17, 300, 250.25), 100, (1.0, 230.25)),
            ((0, 0, 1.0, 100, 230.25), (1, 10, 1e-17, 300, 250.25), 300, (1e-17, 250.25)),
            ((0, 0, 1e-17, 100, 250.25), (1, 10, 1.0, 300, 230.25), 100, (1e-17, 250.25)),
            ((0, 0, 1e-17, 100, 250.25), (1, 10, 1.0, 300, 230.25), 300, (1.0, 230.25)),
            # A segment straight up is where its first point is.
            ((0, 5, 2, 200, 210), (1, 5, 8, 200, 90), 200, (2, 210)),
            # A quarter of the way along.
            ((0, 0, 0, 100, 250), (1, 10, 8, 300, 90), 150, (2.0, 210.0)),
            # A level segment is level all the way along, at the pixel its points have.
            ((0, 0, 0.1, 100, 247.5), (1, 10, 0.1, 300, 247.5), 133, (0.1, 247.5)),
            ((0, 0, 0.1, 100, 247.5), (1, 10, 0.1, 300, 247.5), 160, (0.1, 247.5)),
            ((0, 0, 0.1, 100, 247.5), (1, 10, 0.1, 300, 247.5), 299, (0.1, 247.5)),
            # The pixel is never past the pixel of a point: here the axis would put it at 249.
            ((0, 0, 0, 100, 248.5), (1, 10, 10, 300, 50), 101, (0.05, 248.5)),
            # Nor is the position: the mouse is inside the pixels of the points, but before the position of the first.
            ((0, 5, 5, 199.5, 150), (1, 10, 10, 300, 50), 199.75, (5.0, 150.0)),
            # Between two points very far outside the limits, on opposite sides, it is where the line crosses.
            ((0, 0, 1e18, 100, 250 - 2e19), (1, 3, -2e18, 160, 250 + 4e19), 120, (0.0, 250.0)),
            ((0, -1e18, -1e18, 100 - 2e19, 250 + 2e19), (1, 1e18, 1e18, 100 + 2e19, 250 - 2e19), 200, (5.0, 150.0)),
            # A point so far away that its pixels are more than a float holds.
            ((0, 0, 0, 100, 250), (1, 10, 10, float("inf"), float("-inf")), 200, (5.0, 150.0)),
        ]

        assert eval graph.interpolate_segment(a, b, x, graph_tests.TEN, graph_tests.TEN, (100, 50, 300, 250)) == expected

    testcase interpolate_segment_narrow:
        description "On an axis whose limits are only just far enough apart for a float, a segment between the limits is where it is drawn."
        parameter x = [ 107, 150, 200, 233, 291 ]

        $ lo = 2e11
        $ hi = 2e11 + 0.00162
        $ found = graph.interpolate_segment((0, 0, lo, 100, 250), (1, 10, hi, 300, 50), x, graph_tests.TEN, ("time", lo, hi, ()), (100, 50, 300, 250))
        assert eval lo <= found[0] <= hi
        assert eval abs(found[1] - (350 - x)) < 1e-9

    testcase interpolate_segment_huge:
        description "At a size where the place of a segment is a pixel more than a float holds, it is the float furthest that way."

        $ found = graph.interpolate_segment((0, 0, 0, 100, 250), (1, 10, 1e100, 300, float("-inf")), 200, graph_tests.TEN, ("number", 0.0, 1e-12, ()), (100, 0, 300, 1e200))
        assert eval found == (5e99, -1.7976931348623157e308)

    testcase locate_kinds:
        description "On an axis of times the values of a location are datetimes, and on an axis of strings they are the strings."

        $ dt = graph_tests.datetime.datetime
        $ day = ("time", 0.0, 86400.0, ())
        $ names = ("label", -0.5, 2.5, ("a", "b", "c"))

        $ location = graph.locate(graph_tests.geometry(([ 0, 86400 ], [ 0, 10 ]), x=day), 150, 150)
        assert eval location.x == dt(1970, 1, 1, 6)
        assert eval graph_tests.describe(location.lines[0]) == (0, dt(1970, 1, 1), 0.0, (100, 250), 2.5, (150, 200))

        $ location = graph.locate(graph_tests.geometry(([ 0, 10 ], [ 0, 86400 ]), y=day), 150, 150)
        assert eval location.y == dt(1970, 1, 1, 12)
        assert eval graph_tests.describe(location.lines[0]) == (0, 0.0, dt(1970, 1, 1), (100, 250), dt(1970, 1, 1, 6), (150, 200))

        # A time that a datetime can't hold.
        $ location = graph.locate(graph_tests.geometry(([ 0, 1e18 ], [ 0, 10 ]), x=("time", 0.0, 1e18, ())), 300, 150)
        assert eval location.x is None
        assert eval graph_tests.describe(location.lines[0]) == (1, None, 10.0, (300, 50), 10.0, (300, 50))

        # Times only just far enough apart for a float: the line is where it is drawn.
        $ narrow = ("time", 2e11, 2e11 + 0.00162, ())
        $ location = graph.locate(graph_tests.geometry(([ 0, 10 ], [ 2e11, 2e11 + 0.00162 ]), y=narrow), 233, 150)
        assert eval abs(location.lines[0].interpolated_pos[1] - 117) < 1e-9
        assert eval location.lines[0].interpolated_pos[0] == 233

        # Strings along x: the plot is 300 wide here, so each string has 100 pixels.
        $ location = graph.locate(graph_tests.geometry(([ 0, 1, 2 ], [ 0, 10, 0 ]), x=names, rect=(0, 50, 300, 250)), 100, 150)
        assert eval location.x == "b"
        assert eval graph_tests.describe(location.lines[0]) == (0, "a", 0.0, (50, 250), 5.0, (100, 150))

        # Strings along y: there is nothing between two strings, though there is a place on the line.
        $ location = graph.locate(graph_tests.geometry(([ 0, 10 ], [ 0, 2 ]), y=names, rect=(100, 0, 300, 300)), 200, 30)
        assert eval location.y == "c"
        assert eval graph_tests.describe(location.lines[0]) == (0, 0.0, "a", (100, 250), None, (200, 150))

    testcase decide_event:
        description "What a graph does about a mouse event: it reports the mouse moving in the plot, reports once that it has left, and takes a press and a release in the plot as a click. Until it has been drawn, it does nothing."
        parameter (what, drawn, inside, hovering, pressed, has_hover, has_click, expected) = [
            # Moving.
            ("motion", True, True, False, False, True, True, ("hover", True, False)),
            ("motion", True, True, True, False, True, True, ("hover", True, False)),
            ("motion", True, False, True, False, True, True, ("leave", False, False)),
            ("motion", True, False, False, False, True, True, (None, False, False)),
            ("motion", True, True, False, True, True, True, ("hover", True, True)),
            ("motion", True, False, True, True, True, True, ("leave", False, True)),
            # With no hover callback, moving does nothing, and what was remembered is kept.
            ("motion", True, True, False, False, False, True, (None, False, False)),
            ("motion", True, False, True, False, False, True, (None, True, False)),
            # Not drawn: the mouse isn't known to have left.
            ("motion", False, False, True, True, True, True, (None, True, True)),
            ("motion", False, False, False, False, True, True, (None, False, False)),
            ("down", False, False, True, False, True, True, (None, True, False)),
            ("down", False, False, False, True, True, True, (None, False, False)),
            ("down", False, True, False, False, True, True, (None, False, False)),
            ("up", False, False, True, True, True, True, (None, True, False)),
            # Pressing.
            ("down", True, True, False, False, True, True, (None, False, True)),
            ("down", True, False, False, False, True, True, (None, False, False)),
            ("down", True, False, True, True, True, True, (None, True, False)),
            ("down", True, True, True, False, True, False, (None, True, False)),
            # Releasing.
            ("up", True, True, True, True, True, True, ("click", True, False)),
            ("up", True, True, False, True, False, True, ("click", False, False)),
            ("up", True, True, False, False, True, True, (None, False, False)),
            ("up", True, False, True, True, True, True, (None, True, False)),
            ("up", True, True, True, True, True, False, (None, True, False)),
            # The button pressed or released with a key that makes it something else ends a press.
            ("cancel", True, True, True, True, True, True, (None, True, False)),
            ("cancel", False, False, False, True, True, True, (None, False, False)),
            ("cancel", True, True, False, False, True, True, (None, False, False)),
        ]

        assert eval graph.decide_event(what, drawn, inside, hovering, pressed, has_hover, has_click) == expected

    testcase geometry_lines:
        description "A graph says where its lines are, with the number each has among its series, and with None for a graph that has no lines or no plot."

        $ g = graph.Graph().bar([ 1, 2 ], [ 3, 4 ]).plot([ 1, 2 ], [ 5, None ], label="a", color="#f00").scatter([ 1 ], [ 1 ]).plot([ 1, 2 ], [ 1, 2 ])
        $ ops, geometry = g.build(400, 300, graph_tests.measure)
        $ rect, x, y, lines = geometry

        assert eval ops == graph_tests.plan(g)
        assert eval [ i[:3] for i in lines ] == [ (1, "a", graph_tests.RED), (3, None, graph.default_theme.palette[3]) ]
        assert eval lines[0][3:] == ((1.0, 2.0), (5.0, None))
        assert eval x[0] == "number" and x[1] < 1 and x[2] > 2
        assert eval y == ("number", 0.0, 5.0, ())
        assert eval rect[0] < rect[2] and rect[1] < rect[3] and graph_tests.is_inside([ rect[:2], rect[2:] ], (0, 0, 400, 300))

    testcase geometry_none:
        description "A graph with no lines, or too small to have a plot, has nowhere for the mouse to be."
        parameter (code, width, height) = [
            ("g", 400, 300),
            ("g.bar([ 1, 2 ], [ 3, 4 ])", 400, 300),
            ("g.scatter([ 1, 2 ], [ 3, 4 ])", 400, 300),
            ("g.pie([ 1, 2 ])", 400, 300),
            ("g.radar([ 'a', 'b', 'c' ], [ 1, 2, 3 ])", 400, 300),
            ("g.plot([ 1, 2 ], [ 3, 4 ])", 30, 40),
        ]

        $ g = graph_tests.run(code, graph.Graph())
        assert eval g.build(width, height, graph_tests.measure)[1] is None
        assert eval g.build(width, height, graph_tests.measure)[0] == graph_tests.plan(g, width, height)

    testcase callback_checked:
        description "A callback is a function or None, and giving one returns the graph and leaves it as it was drawn."
        parameter name = [ "on_hover", "on_click" ]

        $ g = graph.Graph().plot([ 1, 2 ])
        $ canvas = graph_tests.render(g)
        assert eval graph_tests.raises(ValueError, getattr(g, name), "print")
        assert eval getattr(g, name)(graph_tests.record_other) is g
        assert eval getattr(g, name)(None) is g
        assert eval g.visit() == [ canvas ]

    testcase event_hover:
        description "The hover callback is called with the location each time the mouse moves in the plot, once with None when it has left, and not again until it is back."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        assert eval graph_tests.send(g, "motion", 1, 1) is None
        assert eval graph_tests.recorder.hovers == [ ]

        assert eval graph_tests.send(g, "motion", x, y) is None
        assert eval len(graph_tests.recorder.hovers) == 1
        assert eval graph_tests.is_at_middle(graph_tests.recorder.hovers[0], g)

        $ graph_tests.send(g, "motion", x + 2, y)
        assert eval len(graph_tests.recorder.hovers) == 2
        assert eval graph_tests.close(graph_tests.recorder.hovers[1].pos, (x + 2, y))

        $ graph_tests.send(g, "motion", 1, 1)
        $ graph_tests.send(g, "motion", 2, 2)
        assert eval graph_tests.recorder.hovers[2:] == [ None ]

        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 4 and graph_tests.recorder.hovers[3] is not None
        assert eval graph_tests.recorder.clicks == [ ]

    testcase event_click:
        description "A press and a release in the plot call the click callback, and the click then does nothing else. A release that wasn't pressed in the plot, or isn't in it, is left for the rest of the game."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        assert eval graph_tests.send(g, "down", x, y) is None
        assert eval graph_tests.send(g, "up", x, y) == "ignored"
        assert eval len(graph_tests.recorder.clicks) == 1
        assert eval graph_tests.is_at_middle(graph_tests.recorder.clicks[0], g)

        # Released without being pressed.
        assert eval graph_tests.send(g, "up", x, y) is None

        # Pressed outside the plot, and released in it.
        assert eval graph_tests.send(g, "down", 1, 1) is None
        assert eval graph_tests.send(g, "up", x, y) is None

        # Pressed in the plot, and released outside it. That press doesn't make the next release a click.
        assert eval graph_tests.send(g, "down", x, y) is None
        assert eval graph_tests.send(g, "up", 1, 1) is None
        assert eval graph_tests.send(g, "up", x, y) is None

        assert eval len(graph_tests.recorder.clicks) == 1
        assert eval graph_tests.recorder.hovers == [ ]

    testcase event_click_modified:
        description "The button released or pressed with the control key held isn't a click, and ends a press that was made in the plot."
        parameter what = [ "up", "down" ]

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        assert eval graph_tests.send(g, "down", x, y) is None
        assert eval graph_tests.send(g, what, x, y, graph_tests.pygame.KMOD_LCTRL) is None
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval graph_tests.recorder.clicks == [ ]

    testcase event_click_replaced:
        description "A press is the start of a click for the callback the graph had then: not for one it is given afterwards, and still for that one when it is given again."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        $ graph_tests.send(g, "down", x, y)
        $ g.on_click(None).on_hover(None)
        $ g.on_click(graph_tests.record_other)
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval graph_tests.recorder.others == [ ] and graph_tests.recorder.clicks == [ ]

        # Given back the callback it had when it was pressed, before the release.
        $ g.on_click(graph_tests.record_click)
        $ graph_tests.send(g, "down", x, y)
        $ g.on_click(graph_tests.record_other)
        $ g.on_click(graph_tests.record_click)
        assert eval graph_tests.send(g, "up", x, y) == "ignored"
        assert eval graph_tests.recorder.others == [ ] and len(graph_tests.recorder.clicks) == 1

        # Given the same callback again, as a screen that sets it each time it's run does.
        $ graph_tests.send(g, "down", x, y)
        $ g.on_click(graph_tests.record_click)
        assert eval graph_tests.send(g, "up", x, y) == "ignored"
        assert eval len(graph_tests.recorder.clicks) == 2

    testcase event_click_result:
        description "What the click callback returns, when it isn't None, is what the interaction ends with."

        $ graph_tests.recorder.reset()
        $ graph_tests.recorder.result = "chosen"
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) == "chosen"

    testcase event_no_callbacks:
        description "A graph only acts on the mouse for the callbacks it has."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched().on_hover(None)
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        $ graph_tests.send(g, "motion", x, y)
        assert eval graph_tests.recorder.hovers == [ ]
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) == "ignored"

        $ g.on_click(None).on_hover(graph_tests.record_hover)
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval len(graph_tests.recorder.clicks) == 1
        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 1

    testcase event_not_drawn:
        description "Until a graph has been drawn, and again once it has changed, it doesn't call its callbacks, and it still reports the mouse leaving once it is drawn."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ x, y = graph_tests.find_middle(g)

        # Before it has been drawn.
        $ graph_tests.send(g, "motion", x, y)
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval graph_tests.recorder.hovers == [ ] and graph_tests.recorder.clicks == [ ]

        $ graph_tests.render(g)
        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 1

        # Changed, and not drawn again. The mouse moving out of where the plot was isn't reported as leaving.
        $ g.xlabel("Changed")
        $ graph_tests.send(g, "motion", 1, 1)
        $ graph_tests.send(g, "motion", x, y)
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval len(graph_tests.recorder.hovers) == 1 and graph_tests.recorder.clicks == [ ]

        # Drawn again, the mouse leaving is reported.
        $ graph_tests.render(g)
        $ graph_tests.send(g, "motion", 1, 1)
        assert eval graph_tests.recorder.hovers[1:] == [ None ]

    testcase event_tiny:
        description "A graph that has been drawn, and is then offered less than a pixel, has no plot for the mouse to be in."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)
        $ g.render(0, 0, 0, 0)

        $ graph_tests.send(g, "motion", x, y)
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) is None
        assert eval graph_tests.recorder.hovers == [ ] and graph_tests.recorder.clicks == [ ]

    testcase event_plot_lost:
        description "When a graph the mouse is over is drawn again with no plot, the mouse is reported as having left."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)
        $ graph_tests.send(g, "motion", x, y)

        $ graph_tests.render(g, 30, 40)
        $ graph_tests.send(g, "motion", x, y)
        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 2 and graph_tests.recorder.hovers[1] is None

    testcase event_callback_raises:
        description "A hover callback that raises has still been told where the mouse is, so it is told when the mouse leaves."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        $ graph_tests.recorder.failing = True
        assert eval graph_tests.raises(RuntimeError, graph_tests.send, g, "motion", x, y)
        $ graph_tests.recorder.failing = False

        $ graph_tests.send(g, "motion", 1, 1)
        assert eval len(graph_tests.recorder.hovers) == 2 and graph_tests.recorder.hovers[1] is None

    testcase event_callback_replaced:
        description "A callback that replaces another is the one called from then on, and removing the hover callback doesn't report the mouse leaving."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)
        $ graph_tests.send(g, "motion", x, y)

        # Removed while the mouse is in the plot, and then given again once it has left.
        $ g.on_hover(None)
        $ graph_tests.send(g, "motion", x + 1, y)
        assert eval len(graph_tests.recorder.hovers) == 1
        $ g.on_hover(graph_tests.record_other)
        $ graph_tests.send(g, "motion", 1, 1)
        assert eval graph_tests.recorder.others == [ None ]

        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.others) == 2 and len(graph_tests.recorder.hovers) == 1

        $ g.on_click(graph_tests.record_other)
        $ graph_tests.send(g, "down", x, y)
        assert eval graph_tests.send(g, "up", x, y) == "ignored"
        assert eval len(graph_tests.recorder.others) == 3 and graph_tests.recorder.clicks == [ ]

    testcase event_callback_changes:
        description "A callback can change the graph. It was called with where the mouse was in the graph as it was drawn, and isn't called again until the graph is drawn again."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)

        $ graph_tests.recorder.changing = g
        $ graph_tests.send(g, "motion", x, y)
        assert eval graph_tests.close(graph_tests.recorder.hovers[0].pos, (x, y))
        assert eval "Changed 1" in graph_tests.find_texts(graph_tests.plan(g))

        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 1

        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)
        $ graph_tests.send(g, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 2
        assert eval graph_tests.close(graph_tests.recorder.hovers[1].pos, (x, y))

    testcase event_pickled:
        description "A graph is pickled with its callbacks, and without what the mouse was doing. A graph that has none, as one saved before graphs had callbacks, acts on the mouse as a graph with none."

        $ graph_tests.recorder.reset()
        $ g = graph_tests.make_watched()
        $ graph_tests.render(g)
        $ x, y = graph_tests.find_middle(g)
        $ graph_tests.send(g, "motion", x, y)
        $ graph_tests.send(g, "down", x, y)

        $ loaded = graph_tests.pickle.loads(graph_tests.pickle.dumps(g, graph_tests.pickle.HIGHEST_PROTOCOL))
        $ graph_tests.render(loaded)

        # Neither the press nor the mouse being in the plot came with it.
        assert eval graph_tests.send(loaded, "up", x, y) is None
        $ graph_tests.send(loaded, "motion", 1, 1)
        assert eval len(graph_tests.recorder.hovers) == 1

        $ graph_tests.send(loaded, "motion", x, y)
        assert eval len(graph_tests.recorder.hovers) == 2

        $ plain = graph_tests.pickle.loads(graph_tests.pickle.dumps(graph.Graph().plot([ 1, 2 ]), graph_tests.pickle.HIGHEST_PROTOCOL))
        $ graph_tests.render(plain)
        assert eval graph_tests.send(plain, "motion", 200, 150) is None
        $ graph_tests.send(plain, "down", 200, 150)
        assert eval graph_tests.send(plain, "up", 200, 150) is None

    ###########################################################################
    # In the game.

    testcase survives_load:
        description "A graph in a variable is saved with the game, and is drawn again when the game is loaded."

        run Jump("graph_tests_story")
        advance until "First."
        assert eval graph_tests_graph.visit() != [ ] timeout 1.0
        run Function(renpy.save, graph_tests.save_slot, include_screenshot=False)

        # The graph is changed and hidden after saving, so the assertions below can only pass if loading restores it.
        advance until "Third."
        assert eval "After" in graph_tests.find_texts(graph_tests.plan(graph_tests_graph))

        run Function(renpy.load, graph_tests.save_slot)
        assert eval "Before" in graph_tests.find_texts(graph_tests.plan(graph_tests_graph)) timeout 1.0
        assert eval graph_tests_graph.visit() != [ ] timeout 1.0

        advance until "Third."

    testcase survives_rollback:
        description "Rolling back past a change to a graph that is showing undoes the change and draws the graph again as it was, and rolling forward changes it again."

        run Jump("graph_tests_story")
        advance until "Second."
        assert eval graph_tests_graph.visit() != [ ] timeout 1.0
        assert eval "After" in graph_tests.find_texts(graph_tests.plan(graph_tests_graph))
        $ graph_tests.seen.canvas = graph_tests_graph.visit()[0]

        run Rollback()
        assert "Middle."
        assert eval "Before" in graph_tests.find_texts(graph_tests.plan(graph_tests_graph))

        # The canvas that drew the changed graph is replaced, without anything else asking for that.
        assert eval graph_tests.is_redrawn(graph_tests_graph) timeout 1.0
        $ graph_tests.seen.canvas = graph_tests_graph.visit()[0]

        advance until "Second."
        assert eval "After" in graph_tests.find_texts(graph_tests.plan(graph_tests_graph))
        assert eval graph_tests.is_redrawn(graph_tests_graph) timeout 1.0

        advance until "Third."

    testcase rollback_not_saved:
        description "The canvases that drew a graph before it was changed aren't kept for rollback, where they would be saved with the game."

        run Jump("graph_tests_story")
        advance until "Second."
        assert eval graph_tests_graph.visit() != [ ] timeout 1.0
        assert eval graph_tests.count_canvases(renpy.game.log.log) == 0
        advance until "Third."

    testcase redrawn_when_changed:
        description "A graph that is changed while it's showing is drawn again, without anything else asking for that."

        run Jump("graph_tests_story")
        advance until "First."
        assert eval graph_tests_graph.visit() != [ ] timeout 1.0
        $ graph_tests.seen.canvas = graph_tests_graph.visit()[0]

        $ graph_tests_graph.xlabel("Changed")
        assert eval graph_tests.is_redrawn(graph_tests_graph) timeout 1.0
        advance until "Third."

    testcase watched_hover:
        description "As the mouse moves over a graph in a screen, its hover callback is called with where the mouse is in the graph, and with None once the mouse has left the plot."

        $ graph_tests.recorder.reset()
        run Jump("graph_tests_watched")
        advance until "One."
        assert eval graph_tests_watched.visit() != [ ] timeout 1.0

        # The graph is at (100, 100), so this is (200, 150) in it, which is in its plot.
        move pos (300, 250)
        assert eval len(graph_tests.recorder.hovers) > 0 timeout 1.0
        assert eval graph_tests.close(graph_tests.recorder.hovers[-1].pos, (200, 150))

        $ rect = graph_tests.find_shown_rect(graph_tests_watched)
        assert eval graph_tests.close(graph_tests.recorder.hovers[-1].x, (200 - rect[0]) / (rect[2] - rect[0]) * 10)
        assert eval graph_tests.close(graph_tests.recorder.hovers[-1].y, (rect[3] - 150) / (rect[3] - rect[1]) * 10)

        move pos (20, 20)
        assert eval graph_tests.recorder.hovers[-1] is None timeout 1.0
        $ count = len(graph_tests.recorder.hovers)
        move pos (30, 30)
        move pos (20, 20)
        assert eval len(graph_tests.recorder.hovers) == count
        assert eval graph_tests.recorder.hovers.count(None) == 1

        advance until "Four."

    testcase watched_click:
        description "A click on the plot of a graph in a screen calls its click callback and doesn't advance the game, unless the callback returns a value. A click elsewhere advances the game."

        $ graph_tests.recorder.reset()
        run Jump("graph_tests_watched")
        advance until "One."
        assert eval graph_tests_watched.visit() != [ ] timeout 1.0

        click pos (300, 250)
        assert eval len(graph_tests.recorder.clicks) == 1 timeout 1.0
        assert eval graph_tests.close(graph_tests.recorder.clicks[0].pos, (200, 150))
        pause 0.3
        assert "One."

        click pos (20, 20)
        assert "Two." timeout 2.0
        assert eval len(graph_tests.recorder.clicks) == 1

        $ graph_tests.recorder.result = True
        click pos (300, 250)
        assert "Three." timeout 2.0
        assert eval len(graph_tests.recorder.clicks) == 2

        move pos (20, 20)
        advance until "Four."

    testcase watched_rollback:
        description "Rolling back past where a graph was given another callback gives it back the one it had."

        $ graph_tests.recorder.reset()
        run Jump("graph_tests_watched")
        advance until "Three."
        assert eval graph_tests_watched.visit() != [ ] timeout 1.0

        move pos (300, 250)
        assert eval len(graph_tests.recorder.others) > 0 timeout 1.0
        assert eval graph_tests.recorder.hovers == [ ]

        move pos (20, 20)
        run Rollback()
        assert "Two." timeout 2.0
        $ graph_tests.recorder.reset()

        move pos (300, 250)
        assert eval len(graph_tests.recorder.hovers) > 0 timeout 1.0
        assert eval graph_tests.recorder.others == [ ]

        move pos (20, 20)
        advance until "Four."

    testcase watched_load:
        description "A graph with callbacks is saved with the game, and calls them again when the game is loaded."

        $ graph_tests.recorder.reset()
        run Jump("graph_tests_watched")
        advance until "One."
        assert eval graph_tests_watched.visit() != [ ] timeout 1.0
        run Function(renpy.save, graph_tests.save_slot, include_screenshot=False)

        advance until "Four."
        run Function(renpy.load, graph_tests.save_slot)
        assert "One." timeout 2.0
        assert eval graph_tests_watched.visit() != [ ] timeout 1.0
        $ graph_tests.recorder.reset()

        move pos (300, 250)
        assert eval len(graph_tests.recorder.hovers) > 0 timeout 1.0
        assert eval graph_tests.close(graph_tests.recorder.hovers[-1].pos, (200, 150))

        click pos (300, 250)
        assert eval len(graph_tests.recorder.clicks) == 1 timeout 1.0

        move pos (20, 20)
        advance until "Four."

    testcase demo_pages:
        description "Every page of the demo shows its graphs."
        parameter name = [ "Lines", "Scatter", "Bars", "Pie", "Radar", "Time", "Labels", "Limits", "Themes", "Sizes", "Interactive" ]

        run Jump("start")
        pause until screen "graph_demo"
        click text name
        assert eval renpy.get_screen_variable("page", screen="graph_demo") == name timeout 1.0
        assert eval all(g.visit() for g in graph_demo.graphs[name]) timeout 1.0

    testcase demo_interactive:
        description "The demo's interactive page shows what its graph says of the mouse, and what was clicked."

        $ graph_demo.forget()
        run Jump("start")
        pause until screen "graph_demo"
        click text "Interactive"
        assert eval all(g.visit() for g in graph_demo.graphs["Interactive"]) timeout 1.0
        assert eval renpy.get_displayable("graph_demo", "graph_demo_tooltip") is None
        assert eval renpy.get_displayable("graph_demo", "graph_demo_clicked") is None

        move pos (640, 330)
        assert eval graph_demo.pointer.location is not None timeout 1.0
        assert eval graph_tests.close(graph_demo.pointer.location.pos, (600, 260))
        assert eval renpy.get_displayable("graph_demo", "graph_demo_tooltip") is not None timeout 1.0

        click pos (640, 330)
        assert eval graph_demo.pointer.clicked is not None timeout 1.0
        assert eval renpy.get_displayable("graph_demo", "graph_demo_clicked") is not None timeout 1.0

        move pos (640, 5)
        assert eval graph_demo.pointer.location is None timeout 1.0
        assert eval renpy.get_displayable("graph_demo", "graph_demo_tooltip") is None timeout 1.0
