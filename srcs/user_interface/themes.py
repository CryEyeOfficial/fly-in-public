"""Theming, asset loading, and reusable UI panel templates."""

from typing import Callable

import arcade
from arcade import color
from arcade.gui import (
    UIBoxLayout, UIFlatButton, UILabel,
    UISlider, UIWidget,
)
from arcade.gui.experimental import UIScrollArea
from arcade.gui.experimental.scroll_area import UIScrollBar
from arcade.types import Color

from ..mapping import Drone


class AssetTheme:

    font_ui = "assets/fonts/closeness.regular.ttf"
    font_coach = "assets/fonts/kremlin.ttf"
    font_ui_name = "Closeness"
    font_coach_name = "Kremlin"

    drone_gif = "assets/stalker.gif"
    coach_gif = "assets/coach.gif"
    death_gif = "assets/death.gif"
    background_gif = "assets/background2.gif"

    icon_blunder = "assets/score_icons/blunder.png"
    icon_brilliant = "assets/score_icons/brilliant.png"
    icon_alternative = "assets/score_icons/alternative.png"
    icon_forced = "assets/score_icons/forced.png"
    icon_miss = "assets/score_icons/inaccuracy.png"

    drone_pfps: list[str] = [
        "assets/profile/stalker_pfp1.png", "assets/profile/stalker_pfp2.png",
        "assets/profile/stalker_pfp3.png", "assets/profile/stalker_pfp4.png",
        "assets/profile/stalker_pfp5.png"]

    voice_lines: list[str] = [
        "assets/voice_lines/blunder.mp3",
        "assets/voice_lines/perfect.mp3",
        "assets/voice_lines/fork.mp3",
        "assets/voice_lines/move_out.mp3",
        "assets/voice_lines/cheater.mp3",
        "assets/voice_lines/intro.mp3"]
    death_sound = "assets/music/death.mp3"
    win_sound = "assets/music/win.mp3"
    lose_sound = "assets/music/lose.mp3"
    background_music = "assets/music/background_music.mp3"
    panel_bg = color.GRAY
    panel_border = color.ORANGE
    title_bar_bg = color.ORANGE
    title_bar_text = color.BLACK
    close_btn_color = color.RED
    label_color = color.WHITE
    capacity_color = color.CYAN

    coach_window_title = "Monolith Commander"
    coach_intro_text = (
        "Listen carefully, Stalker.\n"
        "The Zone is watching. Guide these drones "
        "to the Monolith and do not fail.")
    coach_line_blunder = (
        "What the hell are you doing, Stalker ?! "
        "{drone} wastes precious time.\n"
        "A move like that will get you killed in the Zone.")
    coach_line_brilliant = (
        "The path is chosen. {drone} moves to {target}.\n"
        "The Monolith sees all, Stalker.")
    coach_line_alternative = (
        "{drone} takes an unexpected route to {target}.\n"
        "The Zone does not forgive mistakes.")
    coach_line_alternative_non_prio = (
        "{drone} takes an unexpected route to {target}.\n"
        "The monolith has seen a priority path but you did not follow !")
    coach_line_forced = (
        "{drone} transit to {target} confirmed.\n"
        "Stay alert. Anomalies shift without warning.")
    coach_line_default = "{drone} moves to {target}."
    coach_cheat_text = (
        "Betrayal detected, Stalker.\n"
        "The Monolith demands retribution.\n"
        "Airstrike inbound T-{secs}...")
    coach_better_win_text = (
        "Extraordinary, Stalker!\n"
        "The Monolith itself must have guided your steps."
        "Not even our finest algorithms could match your path."
        "You are chosen."
    )
    coach_default_win_text = (
        "Curious, Stalker.\n"
        "You walk in perfect sync with the machine."
        "The Zone has never seen such balance."
        "Perhaps you and the algorithm are one and the same."
    )
    coach_divergent_win_text = (
        "Curious, Stalker.\n"
        "You did not walk in perfect sync with the machine "
        "yet you achieved the same result !"
        " The Monolith will be pleased !"
    )
    coach_subpar_win_text = (
        "You stumbled, Stalker.\n"
        "The machine found what you could not."
        "The Monolith has considered your fate,"
        " and in its infinite wisdom,"
        "has decided to let you live another day. "
        "Do not waste his mercy."
    )
    coach_horrible_win_text = (
        "Disgraceful.\n"
        "Our brothers bled while you wandered like a blind Snork. "
        "The Monolith watched every wasted step."
        "You will receive nothing. "
        "Get out of the Zone before it decides to correct "
        "its mistake of letting you in."
    )
    coach_line_colors: list[Color] = [
        color.RED, color.BLUE_SAPPHIRE,
        color.GREEN, color.LIGHT_GREEN,
        color.YELLOW, color.WHITE]

    drone_descriptions: list[str] = [
        "Wish It Had a Gauss Rifle", "Smells Like Emission Season",
        "Veteran of the Red Forest", "Artifact Hunter on Weekends",
        "Scared of Bloodsuckers", "Lost in the Marshes Again",
        "Monolith Sympathiser", "Ran from a Pseudogiant Once",
        "Buddy Was a Snork", "Anomaly Magnet",
        "Traded a Suit for a Sausage", "Never Trusts a Stalker",
        "Survived Chernobyl, Barely", "Zone-Born and Zone-Proud",
        "Guide for Hire (Cheap)", "Heard the Zone Whisper",
        "Mutant Whisperer", "Stash Hoarder Supreme",
        "Exoskeleton Dreamer", "Freedom Faction Dropout"]

    def coach_line(self, quality: int, drone: str, target: str) -> str:
        """Returns a formatted string with the drones name and target

        with a personalized message based on move quality

        Args:
            quality (int): Move quality id that chooses text template
            drone (str): the name of the drone as a string eg 'D1'
            target (str): the name of the target hub or connection as a string

        Returns:
            r (str): returns the personalized coach message with drone id and

            target name embedded.
        """
        templates = [
            self.coach_line_blunder, self.coach_line_brilliant,
            self.coach_line_alternative, self.coach_line_forced,
            self.coach_line_alternative_non_prio]
        tpl = templates[quality] if quality < len(templates) \
            else self.coach_line_default
        # format here fills placeholders !
        return tpl.format(drone=drone, target=target)

    def coach_rate_win(self, algo_solve_cost: int,
                       solution_cost: int,
                       divergence: bool = False) -> tuple[str, arcade.Sound,
                                                          arcade.types.Color]:
        """
        Returns unique text, sound and color combinations for each win case

        Args:
            algo_solve_cost (int): Homemade algo cost (algo.py) in turns
            solution_cost (int): Passed solutions cost in turns
            divergence (bool, optional): Represent if divergence occured.
                                         Defaults to False.

        Returns:
            r (tuple[str, arcade.Sound, arcade.types.Color]): the response
            message, sound, and message color in that order.
        """
        if solution_cost < algo_solve_cost:
            txt = self.coach_better_win_text
            tc = color.BLUE
            sound = self.win_sound
        elif solution_cost == algo_solve_cost and not divergence:
            txt = self.coach_default_win_text
            tc = color.GREEN
            sound = self.win_sound
        elif solution_cost == algo_solve_cost:
            txt = self.coach_divergent_win_text
            tc = color.GREEN
            sound = self.win_sound
        elif solution_cost <= algo_solve_cost * 1.1:
            print(algo_solve_cost * 1.1)
            txt = self.coach_subpar_win_text
            tc = color.LIGHT_GREEN
            sound = self.win_sound
        else:
            txt = self.coach_horrible_win_text
            tc = color.RED
            sound = self.lose_sound
        return (txt, arcade.load_sound(sound), tc)

    def coach_color(self, quality: int) -> Color:
        """Fetches color for coach text based on move quality.

        Args:
            quality (int): move quality id (eg `0` = `blunder`)

        Returns:
            r (Color): Move quality color for coach message color.
        """
        if quality < len(self.coach_line_colors):
            return self.coach_line_colors[quality]
        return self.coach_line_colors[-1]


class LoadedAssets:
    """Wrapper class for the assets passed in `AssetTheme`."""

    def __init__(self, theme: AssetTheme) -> None:
        """LoadedAssets Class constructor.

        Args:
            theme (AssetTheme): The theme to apply for ui rendering.
                                (Must be `AssetTheme` or inherit from it.)
        """
        self.theme = theme
        arcade.load_font(theme.font_ui)
        arcade.load_font(theme.font_coach)
        self._hint_icons: list[arcade.Texture] = [
            arcade.load_texture(theme.icon_blunder),
            arcade.load_texture(theme.icon_brilliant),
            arcade.load_texture(theme.icon_alternative),
            arcade.load_texture(theme.icon_forced),
            arcade.load_texture(theme.icon_miss)]
        self.voice_lines: list[arcade.Sound] = [
            arcade.load_sound(p) for p in theme.voice_lines]
        self.death_sound: arcade.Sound = arcade.load_sound(theme.death_sound)
        self.pfp_textures: list[arcade.Texture] = [
            arcade.load_texture(p) for p in theme.drone_pfps]

    def hint_icon(self, quality: int) -> arcade.Texture:
        """Returns an arcade texture with an icon relative to move quality.

        Args:
            quality (int): Move quality id. (eg `0` -> `blunder_icon`)

        Returns:
            r (arcade.Texture): arcade texture object of the `hint` image
        """
        return self._hint_icons[min(quality, len(self._hint_icons) - 1)]


class PanelBuilder:
    """Factory for consistent UI widgets. (based on theme)"""

    def __init__(self, theme: AssetTheme) -> None:
        """Class constructor for `PanelBuilder`

        Args:
            theme (AssetTheme): `AssetTheme` Class that
                                contains theme relevant info
        """
        self.theme = theme

    def label(self, text: str,
              text_color: Color | None = None,
              font_size: int = 16,
              width: int = 260, height: int = 20) -> UILabel:
        """Builds a UILabel object based on theme.

        Args:
            text (str): Text to be shown in the Label
            text_color (Color | None, optional): text_color, if None it
                                                 defaults to the default color
                                                 in theme. Defaults to None.
            font_size (int, optional): Font size of the text. Defaults to 16.
            width (int, optional): Label width. Defaults to 260.
            height (int, optional): Label height. Defaults to 20.

        Returns:
            r (UILabel): UILabel object with the passed text.
        """
        return UILabel(
            text=text, width=width, height=height,
            text_color=text_color or self.theme.label_color,
            multiline=False, font_name=self.theme.font_ui_name,
            font_size=font_size)

    def progress_bar(self, start: int,
                     maximum: int, current: int) -> UISlider:
        """Builds a progress bar (Deactivated `UISlider`).

        Args:
            start (int): Start Value (left)
            maximum (int): Max Value (right)
            current (int): Current position / state of the bar

        Returns:
            r (UISlider): UISlider object that represent current progress
                      based on passed params stretches to 95 %
                      of available width
        """
        bar = UISlider(min_value=start, max_value=maximum,
                       value=current, size_hint=(0.95, None))
        bar.disabled = True
        return bar

    def title_bar(self, name: str, width: int,
                  on_close: Callable[[], None]) -> UIBoxLayout:
        """Builds a title bar with a close button

        (action depends on passed callable)

        Args:
            name (str): Name of the title bar. (eg `menu`)
            width (int): Width of the title bar.
            on_close (Callable[[], None]): Takes a callable (function)
                                           that takes no arguments,
                                           and returns none.

        Returns:
            r (UIBoxLayout): Returns a UIBoxLayout object (height 30)
                         with theme based color, close button and title.
        """
        bar = UIBoxLayout(
            vertical=False, width=width, height=30, size_hint=None,
        ).with_padding(left=10, right=5, top=5, bottom=5)
        bar.with_background(color=self.theme.title_bar_bg)
        title = UILabel(text=name, font_name=self.theme.font_ui_name,
                        text_color=self.theme.title_bar_text, height=15)
        spacer = UIWidget(size_hint=(1, 1))
        cls_button = UIFlatButton(width=20, height=20)
        cls_button.with_border(width=2, color=self.theme.close_btn_color)
        cls_button.add(UILabel("x", text_color=self.theme.close_btn_color)
                       .with_padding(left=1, top=-3))
        # padding to center the x on the button.

        @cls_button.event("on_click")
        def _close(event: object) -> None:
            """Wrapper to call callable passed in parent.

            Args:
                event (object): Unused but required by arcade.
            """
            on_close()

        bar.add(title)
        bar.add(spacer)  # again empty UIWidget to push title text left
        bar.add(cls_button)
        return bar

    def info_panel(self, width: int = 300, height: int = 110,
                   space: int = 10) -> UIBoxLayout:
        """Builds an info panel based on theme (colors)
        (Empty will need to be filled !)

        Args:
            width (int, optional): Width of the panel. Defaults to 300.
            height (int, optional): Height of the panel. Defaults to 110.
            space (int, optional): Spacing between elements on the panel.
                                   Defaults to 10.

        Returns:
            r (UIBoxLayout): Empty Panel with themed colors
                        (background, outline, etc).
        """
        panel = UIBoxLayout(
            width=width, height=height, size_hint=None,
            space_between=space,
        ).with_padding(top=10, left=10, right=10, bottom=10)
        panel.with_background(color=self.theme.panel_bg)
        panel.with_border(width=3, color=self.theme.panel_border)
        return panel

    def capacity_row(self, current: int,
                     maximum: int) -> tuple[UILabel, UISlider]:
        """Builds a Capacity Text Label with info on current hub/connection
        occupancy also returns a slider (deactivated)
        that shows how full the hub/connection is

        Args:
            current (int): Current occupant amount of the hub or connection
            maximum (int): Max occupant capacity of the hub or connection

        Returns:
            r (tuple[UILabel, UISlider]): Returns a tuple containing the label
                                      (idx 0) and slider (idx 1)
                                      representing hub / connection
                                      occupancy
        """
        label = self.label(f"Capacity: {current} / {maximum}",
                           text_color=self.theme.capacity_color)
        bar = self.progress_bar(0, maximum, current)
        return label, bar

    def drone_scroll_list(self, drones: list[Drone],
                          on_drone_click: Callable[[Drone], None]
                          ) -> UIBoxLayout:
        """Builds a scrollable list of Buttons linked to passed Drone List

        Args:
            drones (list[Drone]): List of Drone Objects to add to the list.
            on_drone_click (Callable[[Drone], None]): Callable that executes
                                                      when a drone button
                                                      is clicked.
                                                      Takes `Drone` Object
                                                      as arg,
                                                      returns `None`.

        Returns:
            UIBoxLayout: Returns a UIBoxLayout with `N drones * 35` height.
                         Drone buttons are spaced by `5 pixels`.
        """
        nb = len(drones)
        box = UIBoxLayout(height=35 * nb + 5, size_hint=(1, None),
                          space_between=5)
        box.with_background(color=Color(48, 50, 52))
        box.with_padding(top=5)
        for drone in drones:
            db = UIFlatButton(height=30, size_hint=(0.95, None))
            db.with_background(color=Color(0, 0, 0))
            db.add(UILabel(text=f"Drone {drone.id}",
                           text_color=Color(0, 0, 0),
                           font_name=self.theme.font_ui_name))
            db.with_border(color=self.theme.panel_border)

            @db.event("on_click")
            def _click(event: object, d: Drone = drone) -> None:
                """Event handler for Drone buttons.

                Args:
                    event (object): Arcade event object, not used.
                    d (Drone, optional): `Drone` obj linked to button.
                                         Defaults to drone (passed object).
                """
                on_drone_click(d)

            box.add(db)
        wrapper = UIBoxLayout(vertical=False, width=260, height=200,
                              size_hint=(0.9, 0.9))
        scroll = wrapper.add(UIScrollArea(size_hint=(1, 1)))
        scroll.with_border(color=self.theme.panel_border)
        scroll.add(box)
        wrapper.add(UIScrollBar(scroll))
        return wrapper
