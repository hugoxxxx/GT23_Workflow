"""Supplement older external film libraries without overwriting user files."""

STOCKS = (
    ("CineStill", "CineStill 50D", ("CINESTILL50D", "CINESTILL 50 D")),
    ("CineStill", "CineStill 400D", ("CINESTILL400D", "CINESTILL 400 D", "400DYNAMIC")),
    ("CineStill", "CineStill 800T", ("CINESTILL800T", "CINESTILL 800 T")),
    ("CineStill", "CineStill BwXX", ("CINESTILLBWXX", "CINESTILL BW XX", "CINESTILL DOUBLE-X")),
    ("HARMAN", "HARMAN Phoenix 200", ("红凤凰", "PHOENIX 200", "PHOENIX200")),
    ("HARMAN", "HARMAN Phoenix II 200", ("蓝凤凰", "PHOENIX II", "PHOENIXII", "PHOENIX 2 200")),
)


def supplement(films):
    for brand, name, aliases in STOCKS:
        films.setdefault(brand, {}).setdefault(name, {
            "features": aliases, "edge_code": name.upper()
        })
    return films


def choices(films, custom=()):
    # Keep nicknames in the picker only. The output uses the film's actual name.
    labels = {name: name + (" · " + aliases[0] if brand == "HARMAN" else "")
              for brand, name, aliases in STOCKS}
    items = [(labels.get(name, f"[{brand}] {name}"), name)
             for brand, group in films.items() for name in group]
    return [(name, name) for name in sorted(custom, key=str.casefold)] + sorted(items)
