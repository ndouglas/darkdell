# Darkdell
My [blog](https://darkdell.net/), written and maintained by Hugo.

## Days

`/days/` is a calendar of study days (a day is quiet or marked; a marked day opens to what it held) and three charts. Everything comes from `content/days/record.json`, which `python days.py` (or `make days`) refreshes from the two files bottomuplabs.ai already publishes: `https://bottomuplabs.ai/timeline.json` and `https://blog.bottomuplabs.ai/days.json`. No login or secret is involved. `make deploy` refreshes it first; if the fetch fails the committed copy is used. `build.py` never touches the network.

To add your own words to a day, make `content/days/YYYY/MM/DD.md` (`make day` does it). It is plain Markdown, shown as written on that day's page, and an empty file is fine. The section writes nothing in your voice.
