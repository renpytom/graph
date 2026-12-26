# A demonstration of the graphing library in libs/graph/graph_ren.py. Run it with:
#
#     ./run.sh scratch/graph_demo
#
# Each page shows one or more graphs, made by the code below.

define config.screen_width = 1280
define config.screen_height = 720
define config.window_title = "Graph Demo"

# The two themes of the Themes page. A game that wants every graph to look like one of these would set
# graph.default_theme to it.
define graph_demo.paper = graph.Theme(
    palette=[ "#c0392b", "#2c6e9c", "#3d8b54", "#b7791f" ],
    background="#f4efe4",
    plot_background="#fbf8f1",
    text_color="#3a3226",
    text_size=22,
    spines=("left", "bottom", "right", "top"),
    axis_width=1.5,
    grid_linestyle=":",
    grid_color="#3a322660",
    linewidth=2.5,
    legend_background="#f4efe4",
    legend_outline_color="#3a3226",
    title_properties={ "bold" : True },
)

define graph_demo.neon = graph.Theme(
    palette=[ "#00f5d4", "#f15bb5", "#fee440", "#9b5de5" ],
    background="#10002b",
    plot_background="#1b0b3a",
    text_color="#e0aaff",
    text_size=22,
    axis_color="#9d4edd",
    grid_color="#9d4edd50",
    grid_linestyle="--",
    linewidth=4,
    markersize=14,
    bar_outline_color="#10002b",
    bar_outline_width=2,
    title_properties={ "color" : "#fff", "italic" : True },
)

init python in graph_demo:

    import datetime
    import math
    import random

    from store import graph, NoRollback

    Graph = graph.Graph

    def lines():
        x = [ i / 4.0 for i in range(41) ]

        g = Graph(title="Line Styles", xlabel="x", ylabel="f(x)")
        g.plot(x, [ math.sin(i) for i in x ], label="solid")
        g.plot(x, [ math.cos(i) for i in x ], label="dashed", linestyle="--")
        g.plot(x, [ math.sin(i) * math.cos(i * 2) for i in x ], label="dotted, thick", linestyle=":", linewidth=6)
        g.plot(x, [ 0.1 * i - 0.5 for i in x ], label="dash-dot, purple", linestyle="-.", color="#c4f")
        g.plot(x, [ 0.3 * math.cos(i * 3) - 1.0 for i in x ], label="custom dashes, thin", linestyle=(16, 4, 2, 4), linewidth=1.5)
        g.legend("right")

        return g

    def markers():
        x = range(8)

        g = Graph(title="Markers, Gaps, and Fills")
        g.plot(x, [ 2, 3, 5, 4, 6, 7, 6, 8 ], label="circles", marker="o")
        g.plot(x, [ 1, 2, None, 3, 2, None, 4, 5 ], label="squares, with gaps", marker="s", linestyle="--")
        g.plot(x, [ 4, 3, 1, -1, -2, 0, 2, 1 ], label="filled", marker="D", fill=0.3)
        g.plot(x, [ 7, 8, 8, 9, 7, 9, 9, 10 ], label="markers only", marker="*", linewidth=0, markersize=18)
        g.legend("right")

        return g

    def scatter():
        r = random.Random(4)

        g = Graph(title="Scatter Plot", xlabel="Height (cm)", ylabel="Weight (kg)")

        for name, marker, dx, dy in [ ("Elves", "o", 0, 0), ("Dwarves", "s", -40, 25), ("Giants", "^", 60, 60) ]:
            xs = [ r.gauss(170 + dx, 9) for _i in range(40) ]
            ys = [ (x - 100) * 0.9 + dy + r.gauss(0, 6) for x in xs ]
            g.scatter(xs, ys, label=name, marker=marker)

        g.legend("upper left")

        return g

    def bubbles():
        r = random.Random(7)

        g = Graph(title="Sizes for Each Point")
        g.scatter([ r.random() * 10 for _i in range(30) ], [ r.random() * 10 for _i in range(30) ],
            size=[ r.choice([ 8, 14, 22, 32 ]) for _i in range(30) ], color="#56b4e9b0")
        g.scatter([ r.random() * 10 for _i in range(12) ], [ r.random() * 10 for _i in range(12) ], marker="x", size=16)
        g.scatter([ r.random() * 10 for _i in range(12) ], [ r.random() * 10 for _i in range(12) ], marker="+", size=16)

        return g

    DAYS = [ "Mon", "Tue", "Wed", "Thu", "Fri" ]

    def bars():
        g = Graph(title="Side by Side Bars", ylabel="Crates sold")
        g.bar(DAYS, [ 12, 18, 9, 22, 30 ], label="Apples")
        g.bar(DAYS, [ 8, 11, 14, 9, 17 ], label="Pears")
        g.bar(DAYS, [ 5, None, 7, 12, 10 ], label="Plums")
        g.legend("upper left")

        return g

    def stacked():
        g = Graph(title="Stacked Bars", ylabel="Gold")
        g.bar(DAYS, [ 30, 45, 28, 50, 62 ], label="Sales", stack="in")
        g.bar(DAYS, [ 10, 5, 12, 8, 20 ], label="Quests", stack="in")
        g.bar(DAYS, [ -20, -22, -18, -25, -30 ], label="Wages", stack="out")
        g.bar(DAYS, [ -5, -15, -4, -6, -12 ], label="Repairs", stack="out")
        g.legend("bottom")

        return g

    def pie():
        g = Graph(title="Pie Chart")
        g.pie([ 45, 25, 15, 10, 5 ], labels=[ "Warrior", "Mage", "Rogue", "Cleric", "Bard" ], explode=[ 0.08, 0, 0, 0, 0 ], fmt="{:.0f}%")

        return g

    def donut():
        g = Graph(title="Donut, with a Legend")
        g.pie([ 3, 2, 2, 1 ], labels=[ "Forest", "Desert", "Tundra", "Swamp" ], colors=[ "#3d8b54", "#e0b050", "#9cc8e0", "#6b705c" ],
            hole=0.55, startangle=0, counterclock=False, fmt="{:.1f}%")
        g.legend("right")

        return g

    STATS = [ "Strength", "Agility", "Intellect", "Charm", "Luck", "Stamina" ]

    def radar():
        g = Graph(title="Radar Plot")
        g.radar(STATS, [ 8, 5, 3, 6, 4, 9 ], label="Knight", marker="o")
        g.radar(STATS, [ 3, 6, 9, 7, 5, 4 ], label="Wizard", linestyle="--", marker="s")
        g.legend("right")

        return g

    def radar_limits():
        g = Graph(title="Radar with Limits and Rings")
        g.radar([ "Fire", "Water", "Earth", "Air", "Light" ], [ 60, 85, 40, 70, 95 ], fill=0.4, color="#e69f00")
        g.ylim(0, 100).yticks([ 25, 50, 75, 100 ], fmt="{:.0f}%")

        return g

    def hours():
        start = datetime.datetime(2026, 12, 24, 6, 0)
        times = [ start + datetime.timedelta(minutes=20 * i) for i in range(40) ]

        g = Graph(title="Time Series: Hours", ylabel="Visitors")
        g.plot(times, [ 40 + 30 * math.sin(i / 6.0) + 6 * math.sin(i * 1.7) for i in range(40) ], label="Market", fill=0.2)
        g.plot(times, [ 20 + 15 * math.cos(i / 5.0) for i in range(40) ], label="Tavern", linestyle="--")
        g.legend("upper right")

        return g

    def years():
        dates = [ datetime.date(2019 + i // 4, 1 + 3 * (i % 4), 1) for i in range(28) ]

        g = Graph(title="Time Series: Years", ylabel="Population")
        g.plot(dates, [ 1200 + 90 * i + 150 * math.sin(i) for i in range(28) ], marker="o", markersize=7)

        return g

    def labels():
        towns = [ "Ashford", "Brindle", "Coldwater", "Dunmere", "Eastwatch", "Fallow" ]

        g = Graph(title="Value against Label", ylabel="Reputation")
        g.plot(towns, [ 12, 40, 35, 60, 48, 75 ], label="Hero", marker="o")
        g.plot(towns, [ 50, 42, 30, 28, 15, 5 ], label="Rival", marker="s", linestyle=":")
        g.legend("center right")

        return g

    def label_scatter():
        g = Graph(title="Labels on Both Axes")
        g.scatter([ "Sword", "Bow", "Staff", "Sword", "Staff", "Bow" ], [ "Common", "Common", "Rare", "Epic", "Epic", "Rare" ],
            size=[ 30, 20, 26, 14, 36, 18 ], marker="D")

        return g

    def limits():
        x = [ i / 10.0 for i in range(-100, 101) ]

        # A theme can be given to one graph. This one gives the legend a background, so it can be read over the lines.
        theme = graph.default_theme.copy(legend_background="#18222ce0", legend_outline_color="#789")

        g = Graph(title="Limits and Ticks", xlabel="xlim(-2\u03c0, 2\u03c0), ylim(-1.5, 1.5)", theme=theme)
        g.plot(x, [ math.sin(i) for i in x ], label="sin")
        g.plot(x, [ math.tan(i) if abs(math.cos(i)) > 0.05 else None for i in x ], label="tan, clipped", linewidth=2)
        g.xlim(-2 * math.pi, 2 * math.pi).ylim(-1.5, 1.5)
        g.xticks([ -2 * math.pi, -math.pi, 0, math.pi, 2 * math.pi ], labels=[ "-2\u03c0", "-\u03c0", "0", "\u03c0", "2\u03c0" ])
        g.yticks([ -1, -0.5, 0, 0.5, 1 ], fmt="{:+.1f}")
        g.legend("lower center")

        return g

    def formatted():
        g = Graph(title="Tick Formats, and a Grid on One Axis", ylabel="Price")
        g.bar([ 2024, 2025, 2026, 2027 ], [ 1250, 1900, 1600, 2400 ], color="#009e73", width=0.5)
        g.xticks([ 2024, 2025, 2026, 2027 ], labels=lambda year: "'{:02d}".format(int(year) % 100))
        g.yticks(fmt="{:,.0f} gp")
        g.grid(True, axis="y")

        return g

    def themed(theme=None):
        g = Graph(title="Harvest", ylabel="Bushels", theme=theme)
        g.bar([ "Spring", "Summer", "Autumn" ], [ 14, 30, 42 ], label="Wheat")
        g.bar([ "Spring", "Summer", "Autumn" ], [ 20, 24, 18 ], label="Barley")
        g.plot([ "Spring", "Summer", "Autumn" ], [ 25, 33, 38 ], label="Target", marker="o", linestyle="--")
        g.legend("upper left")

        return g

    def sized(size=None):
        g = Graph(title="{} x {}".format(*size) if size else "Fills its area", size=size)
        g.plot([ 0, 1, 2, 3, 4, 5 ], [ 0, 1, 4, 9, 16, 25 ], marker="o", label="x\u00b2")
        g.plot([ 0, 1, 2, 3, 4, 5 ], [ 0, 5, 10, 15, 20, 25 ], label="5x")
        g.legend("upper left")

        return g

    class Pointer(NoRollback):
        """
        What the mouse last did over the graph of the Interactive page. This is about the mouse, and not the
        story, so rollback leaves it alone.

        `location`
            The graph.Location of the mouse, or None when it isn't over the plot.

        `clicked`
            The graph.Location that was last clicked, or None.
        """

        location = None
        clicked = None

    pointer = Pointer()

    def hover(location):
        pointer.location = location
        renpy.restart_interaction()

    def click(location):
        pointer.clicked = location
        renpy.restart_interaction()

    def forget():
        """
        Forgets what the mouse did, as it has to be when a game is loaded.
        """

        pointer.location = None
        pointer.clicked = None

    renpy.config.after_load_callbacks.append(forget)

    def interactive():
        days = list(range(1, 15))

        g = Graph(title="Hover and Click", xlabel="Day", ylabel="Visitors")
        g.plot(days, [ 120, 135, 128, 160, 190, 240, 228, 150, 142, 155, 171, 205, 262, 247 ], label="Museum", marker="o")
        g.plot(days, [ 80, 82, 95, 90, 118, 170, 181, 96, None, 104, 99, 133, 176, 190 ], label="Gallery", marker="s")
        g.legend("upper left")
        g.on_hover(hover).on_click(click)

        return g

    def describe(location):
        """
        Returns a string that says what was clicked.
        """

        return "Clicked day {:.1f}, at {:.0f} visitors. Nearest points: {}.".format(
            location.x,
            location.y,
            ", ".join("{} {:.0f}".format(i.label, i.y) for i in location.lines if i.point is not None),
        )

    # The pages, in order. Each is the name of the page, and the functions that make its graphs.
    pages = [
        ("Lines", [ lines, markers ]),
        ("Scatter", [ scatter, bubbles ]),
        ("Bars", [ bars, stacked ]),
        ("Pie", [ pie, donut ]),
        ("Radar", [ radar, radar_limits ]),
        ("Time", [ hours, years ]),
        ("Labels", [ labels, label_scatter ]),
        ("Limits", [ limits, formatted ]),
    ]

    # The graphs of each page, which are made once.
    graphs = { name : [ f() for f in functions ] for name, functions in pages }

    graphs["Themes"] = [ themed(), themed(paper), themed(neon) ]
    graphs["Sizes"] = [ sized((300, 200)), sized((420, 520)), sized() ]

    graphs["Interactive"] = [ interactive() ]

    page_names = [ name for name, _functions in pages ] + [ "Themes", "Sizes", "Interactive" ]

    captions = {
        "Lines" : "plot: colors, widths, the four line styles and a custom dash pattern, markers, gaps where a value is missing, and a filled area.",
        "Scatter" : "scatter: marker shapes, a legend, translucent colors, and a size for each point.",
        "Bars" : "bar: each call is drawn beside the others, unless the calls share a stack. A missing value leaves a bar out.",
        "Pie" : "pie: labels around the slices or in a legend, percentages, an exploded slice, custom colors, and a hole.",
        "Radar" : "radar: two series with markers and a legend, and a plot with its own limits, rings, and tick format.",
        "Time" : "Time series: datetime and date values on the x axis, with ticks on round hours and years.",
        "Labels" : "Value against label: strings on the x axis, and on both axes.",
        "Limits" : "xlim, ylim, xticks, and yticks, with labels given as a list, a function, and a format, and grid lines for one axis.",
        "Themes" : "The same graph with the default theme, which takes its text from the game's style, and with two themes of its own.",
        "Interactive" : "on_hover and on_click: the graph tells the game where the mouse is, and the game draws the dots, the values, and what was clicked.",
        "Sizes" : "Graphs with a size of their own, and one that fills the area it's given. Text and lines stay the same size.",
    }

style graph_demo_button_text:
    size 22
    color "#9ab"
    hover_color "#fff"
    selected_color "#fc6"

style graph_demo_caption:
    size 20
    color "#cde"
    xalign 0.5
    text_align 0.5

screen graph_demo(first="Lines"):

    default page = first

    add Solid("#18222c")

    hbox:
        xalign 0.5
        ypos 14
        spacing 24

        for name in graph_demo.page_names:
            textbutton name:
                text_style "graph_demo_button_text"
                action SetScreenVariable("page", name)

        textbutton "Quit":
            text_style "graph_demo_button_text"
            action Quit(confirm=False)

    $ graphs = graph_demo.graphs[page]

    if page == "Sizes":
        hbox:
            pos (40, 70)
            spacing 20

            add graphs[0] yalign 0.5
            add graphs[1]
            add graphs[2] xysize (420, 400) yalign 1.0

    elif page == "Interactive":
        $ location = graph_demo.pointer.location
        $ clicked = graph_demo.pointer.clicked

        fixed:
            pos (40, 70)
            xysize (1200, 520)

            add graphs[0]

            # Everything here is drawn by the game, from what the graph said of the mouse. Positions are in pixels
            # from the top left of the graph, which is the top left of this fixed.
            if location is not None:
                for line in location.lines:
                    if line.interpolated_pos is not None:
                        add Solid("#fff", xysize=(2, 14)):
                            pos (int(line.interpolated_pos[0]), int(line.interpolated_pos[1]))
                            anchor (0.5, 0.5)

                    if line.pos is not None:
                        add Solid(line.color, xysize=(14, 14)):
                            pos (int(line.pos[0]), int(line.pos[1]))
                            anchor (0.5, 0.5)

                frame:
                    id "graph_demo_tooltip"
                    background "#000c"
                    padding (10, 6)
                    pos (int(location.pos[0]) + (16 if location.pos[0] < 900 else -16), int(location.pos[1]) + 16)
                    xanchor (0.0 if location.pos[0] < 900 else 1.0)

                    vbox:
                        text "Day [location.x:.1f]" size 18 color "#fff"

                        for line in location.lines:
                            if line.point is not None:
                                $ between = "no value" if line.interpolated is None else "{:.0f}".format(line.interpolated)
                                text "[line.label]: [line.y:.0f] on day [line.x:.0f], [between] here" size 18 color line.color

        if clicked is not None:
            text graph_demo.describe(clicked):
                id "graph_demo_clicked"
                style "graph_demo_caption"
                ypos 600
                xsize 1160

    else:
        hbox:
            pos (40, 70)
            spacing 20

            for g in graphs:
                add g xysize ((1200 - 20 * (len(graphs) - 1)) // len(graphs), 560)

    text graph_demo.captions[page]:
        style "graph_demo_caption"
        ypos 646
        xsize 1160

label main_menu:
    return

label start:
    call screen graph_demo(first=__import__("os").environ.get("GRAPH_DEMO_PAGE", "Lines"))
    return
