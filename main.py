"""Offline Android interface for the Instant Football goals model."""
import json
import os

from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex

import model


BG = get_color_from_hex("#10131B")
PANEL = get_color_from_hex("#1B2230")
TEXT = get_color_from_hex("#F2F5FA")
MUTED = get_color_from_hex("#AAB4C4")
ACCENT = get_color_from_hex("#57D6A1")


def field(hint, value="", multiline=False, height=dp(46)):
    return TextInput(text=str(value), hint_text=hint, multiline=multiline,
                     size_hint_y=None, height=height, padding=(dp(12), dp(10)),
                     background_normal="", background_active="",
                     background_color=PANEL, foreground_color=TEXT,
                     hint_text_color=MUTED, cursor_color=ACCENT,
                     font_size="15sp")


class FootballApp(App):
    def build(self):
        self.title = "Instant Football Model"
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        root.canvas.before.clear()
        from kivy.graphics import Color, Rectangle
        with root.canvas.before:
            Color(*BG)
            self.bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._update_bg, size=self._update_bg)

        scroll = ScrollView(do_scroll_x=False)
        body = BoxLayout(orientation="vertical", spacing=dp(9), size_hint_y=None,
                         padding=(0, 0, 0, dp(12)))
        body.bind(minimum_height=body.setter("height"))
        title = Label(text="INSTANT FOOTBALL MODEL", color=ACCENT, bold=True,
                      font_size="21sp", size_hint_y=None, height=dp(38), halign="left")
        title.bind(size=lambda w, s: setattr(w, "text_size", s))
        body.add_widget(title)
        subtitle = Label(text="Offline Poisson + Dixon–Coles predictions", color=MUTED,
                         font_size="13sp", size_hint_y=None, height=dp(25), halign="left")
        subtitle.bind(size=lambda w, s: setattr(w, "text_size", s))
        body.add_widget(subtitle)

        self.inputs = {}
        self._add_section(body, "MATCH")
        self._add_field(body, "Match name", "match", "Home vs Away")
        self._add_section(body, "SCORING AVERAGES")
        self._add_field(body, "Home goals scored per home match", "home_avg_scored_home", "1.20")
        self._add_field(body, "Away goals scored per away match", "away_avg_scored_away", "0.90")
        self._add_section(body, "LAST FIVE RESULTS")
        self._add_field(body, "Home team's last five (venue score; separated by semicolons)",
                        "home_last5", "H 2:1;A 0:1;H 1:0;A 1:1;H 2:0", True, dp(82))
        self._add_field(body, "Away team's last five (venue score; separated by semicolons)",
                        "away_last5", "A 0:1;H 2:2;A 1:0;H 0:0;A 2:1", True, dp(82))
        self._add_section(body, "SEASON POINTS PER GAME")
        self._add_field(body, "Home season PPG", "home_season_ppg", "1.40")
        self._add_field(body, "Away season PPG", "away_season_ppg", "1.20")
        self._add_section(body, "OPTIONAL BOOKMAKER ODDS")
        self._add_field(body, "Home 1X2 odds", "odds_home", "2.30")
        self._add_field(body, "Draw 1X2 odds", "odds_draw", "3.20")
        self._add_field(body, "Away 1X2 odds", "odds_away", "3.30")

        run = Button(text="RUN PREDICTION", size_hint_y=None, height=dp(52),
                     background_normal="", background_color=ACCENT,
                     color=get_color_from_hex("#07130E"), bold=True)
        run.bind(on_release=self.predict)
        body.add_widget(run)
        self.output = Label(text="Enter the match statistics, then tap RUN PREDICTION.",
                            color=TEXT, size_hint_y=None, halign="left", valign="top",
                            font_size="14sp", markup=True)
        self.output.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                         texture_size=lambda w, v: setattr(w, "height", v[1] + dp(20)))
        body.add_widget(self.output)
        scroll.add_widget(body)
        root.add_widget(scroll)
        return root

    def _update_bg(self, widget, *_):
        self.bg_rect.pos = widget.pos
        self.bg_rect.size = widget.size

    def _add_section(self, parent, text):
        label = Label(text=text, color=ACCENT, bold=True, font_size="12sp",
                      size_hint_y=None, height=dp(27), halign="left")
        label.bind(size=lambda w, s: setattr(w, "text_size", s))
        parent.add_widget(label)

    def _add_field(self, parent, hint, key, default="", multiline=False, height=dp(46)):
        widget = field(hint, default, multiline, height)
        self.inputs[key] = widget
        parent.add_widget(widget)

    def _read_match(self):
        data = {key: widget.text.strip() for key, widget in self.inputs.items()}
        for key in ("home_avg_scored_home", "away_avg_scored_away",
                    "home_season_ppg", "away_season_ppg"):
            data[key] = float(data[key])
        for side in ("home", "away"):
            data[f"{side}_last5"] = [v.strip() for v in data[f"{side}_last5"].replace("\n", ";").split(";") if v.strip()]
        odds = [data.pop(k) for k in ("odds_home", "odds_draw", "odds_away")]
        if all(odds):
            parsed = [float(v) for v in odds]
            if any(v <= 1 for v in parsed):
                raise ValueError("Decimal odds must be greater than 1.00")
            data["odds_1x2"] = parsed
        else:
            data.pop("odds_home", None); data.pop("odds_draw", None); data.pop("odds_away", None)
        return data

    def predict(self, *_):
        try:
            match = self._read_match()
            result = model.predict(match)
            rows = {(r["market"], r["selection"]): r for r in result["markets"]}
            def pct(market, selection):
                return rows[(market, selection)]["prob"] * 100
            lines = [f"[b]{result['match']}[/b]",
                     f"Expected goals: [b]{result['xg'][0]:.2f} – {result['xg'][1]:.2f}[/b]",
                     f"Most likely score: [b]{result['top_score']}[/b]", "",
                     "[b]1X2[/b]",
                     f"Home {pct('1X2','Home'):.1f}%   Draw {pct('1X2','Draw'):.1f}%   Away {pct('1X2','Away'):.1f}%",
                     "[b]Double chance[/b]",
                     f"1X {pct('Double Chance','Home or Draw'):.1f}%   12 {pct('Double Chance','Home or Away'):.1f}%   X2 {pct('Double Chance','Draw or Away'):.1f}%",
                     "[b]Goal markets[/b]",
                     f"Over 1.5 {pct('O/U 1.5','Over'):.1f}%   Under 1.5 {pct('O/U 1.5','Under'):.1f}%",
                     f"Over 2.5 {pct('O/U 2.5','Over'):.1f}%   Under 2.5 {pct('O/U 2.5','Under'):.1f}%",
                     f"GG Yes {pct('GG/NG','Yes'):.1f}%   GG No {pct('GG/NG','No'):.1f}%"]
            if result["goal_bounds_flags"]:
                lines += ["", "[b]Goal Bounds flags (model probability ≥90%)[/b]"]
                for row in sorted(result["goal_bounds_flags"], key=lambda r: -r["prob"]):
                    lines.append(f"{row['market'].replace('Goal Bounds ', '')} {row['selection']}: {row['prob']*100:.1f}%")
            if result["big_odds"]:
                lines += ["", "[b]Long-price shortlist (fair odds ≥4.00)[/b]"]
                for row in result["big_odds"]:
                    lines.append(f"{row['market']} — {row['selection']}: {row['prob']*100:.1f}% | fair {row['fair_odds']:.2f}")
            if match.get("odds_1x2"):
                lines += ["", "[b]1X2 bookmaker comparison[/b]"]
                for selection, odd in zip(("Home", "Draw", "Away"), match["odds_1x2"]):
                    row = rows[("1X2", selection)]
                    lines.append(f"{selection}: odds {odd:.2f} | EV {row['prob']*odd:.3f}")
            grouped = {}
            for row in result["markets"]:
                grouped.setdefault(row["market"], []).append(row)
            lines += ["", "[b]ALL MARKET OPTIONS — probability / fair odds[/b]"]
            for market_name, market_rows in grouped.items():
                lines.append(f"[color=57D6A1][b]{market_name}[/b][/color]")
                for row in market_rows:
                    lines.append(f"{row['selection']}: {row['prob']*100:.1f}% / {row['fair_odds']:.2f}")
            lines += ["", "[i]Probabilities are model estimates, not guarantees.[/i]"]
            self.output.text = "\n".join(lines)
        except Exception as exc:
            self.output.text = f"[color=ff7777][b]Input error[/b][/color]\n{str(exc)}"


if __name__ == "__main__":
    FootballApp().run()
