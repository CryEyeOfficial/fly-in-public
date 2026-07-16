"""UIOverlay the main arcade View (all panels, coach, cheat, menu)."""

import random
import sys

import arcade
from arcade import View, Window, color
from arcade.gui import (
    UIAnchorLayout, UIBoxLayout, UIFlatButton,
    UIImage, UILabel, UIManager, UISlider, UIWidget,
)
from arcade.types import Color
from pyglet.media.player import Player as MediaPlayer
from screeninfo import get_monitors

from ..algo import Algorithm
from ..mapping import Drone, DroneConnection, DroneHub, DroneMap
from .map_renderer import MapRenderer
from .themes import AssetTheme, LoadedAssets, PanelBuilder

WINDOW_TITLE: str = "Fly-In"


class UIOverlay(View):

    def __init__(self, dmap: DroneMap, m_width: int, m_height: int,
                 turns: list[list[str]], algo: Algorithm,
                 assets: LoadedAssets, best_moves: int = -1,
                 sound: bool = False) -> None:
        """Class constructor for UIOverlay, UI Overlay handles non map drawing
        such as:

        - Coach Panel
        - Menu Panel
        - Hub and Connection Panels
        - Drone Panels
        - Win Panel
        - Cheat Sprite
        - Background Sprite

        It also handles sound.

        Args:
            dmap (DroneMap): Parsed and serialized Fly-In
            m_width (int): Monitor Width (pixels)
            m_height (int): Monitor Height (pixels)
            turns (list[list[str]]): 2d array of turns each row
                                     representing a turn either
                                     parsed or passed from algo.
            algo (Algorithm): Algorithm class instance
                              used to rate parsed moves.
            assets (LoadedAssets): Loaded assets that hold theme sprites.
            best_moves (int, optional): Turn count of Algo solution.
                                        Defaults to -1.
            sound (bool, optional): Sound toggle. Defaults to False.
        """
        super().__init__()
        self.assets = assets
        self.builder = PanelBuilder(assets.theme)  # builder for UI obj
        self.renderer = MapRenderer(
            dmap, m_width, m_height, turns, algo, assets)

        # background
        self.background_color = color.BLACK
        back_ground = arcade.load_animated_gif(assets.theme.background_gif)
        back_ground.center_x, back_ground.center_y = m_width / 2, m_height / 2
        back_ground.width, back_ground.height = m_width, m_height
        self._bg_sprite = back_ground
        self._bg_list: arcade.SpriteList = arcade.SpriteList()
        self._bg_list.append(back_ground)

        # managers
        self.manager: UIManager = UIManager()
        self.manager_left: UIManager = UIManager()
        self.manager_left.enable()
        self.anchor = UIAnchorLayout(
            width=m_width, height=m_height, size_hint=None)
        self.left_anchor = UIAnchorLayout(
            width=m_width, height=m_height, size_hint=None)
        self.drone_anchor = UIAnchorLayout(
            width=m_width, height=m_height, size_hint=None)

        # info labels
        self.info_turn: UILabel | None = None
        self.info_sub_turn: UILabel | None = None
        # keep reference to improve performance (dont redraw but update.)

        # drone profiles
        self.drone_profiles: dict[Drone, tuple[arcade.Texture, str]] = {}
        for d in dmap.drones:
            self.drone_profiles[d] = (
                random.choice(assets.pfp_textures),
                random.choice(assets.theme.drone_descriptions))

        # state
        self.anim_started: bool = False
        self.current_hub: DroneHub | None = None
        self.current_conn: DroneConnection | None = None
        self.current_drone: Drone | None = None

        # live panel widgets
        self._cap_label: UILabel | None = None
        self._cap_bar: UISlider | None = None
        self._prev_count: int = -1

        # drone window
        self._drone_window: UIBoxLayout | None = None
        self._drone_hdr: UIBoxLayout | None = None
        self._drone_pos_txt: UILabel | None = None
        self._drone_status_txt: UILabel | None = None
        self.drone_dist_txt: UILabel | None = None

        # coach
        self.coach_visible: bool = False
        self._coach_intro: bool = False
        self._coach_text: str = ""
        self._coach_panel: UIBoxLayout | None = None
        self._coach_hdr: UIBoxLayout | None = None
        self._twriter_target: str = assets.theme.coach_intro_text
        self._twriter_idx: int = 0
        self._twriter_color: Color = color.WHITE
        self._twriter_txt: arcade.Text = arcade.Text(
            text="", x=30,
            y=self.renderer.M_HEIGHT - 215,
            color=color.WHITE, font_size=11,
            font_name=assets.theme.font_coach_name,
            width=248, multiline=True, anchor_y="top")
        coach_pfp = arcade.load_animated_gif(assets.theme.coach_gif)
        coach_pfp.width, coach_pfp.height = 140, 140
        coach_pfp.center_x = 160
        coach_pfp.center_y = self.renderer.M_HEIGHT - 120
        self._coach_slist: arcade.SpriteList = arcade.SpriteList()
        self._coach_slist.append(coach_pfp)
        self._coach_player: MediaPlayer | None = None
        self.best_moves = best_moves  # algo solve time
        self.won = False

        # cheat / death
        self._cheating: bool = False
        self._cheat_countdown: float = 0.0
        self._cheat_msg: str = ""
        di = arcade.load_animated_gif(assets.theme.death_gif)
        di.center_x, di.center_y = m_width // 2, m_height // 2
        di.width, di.height = 400, 400
        self._death_slist: arcade.SpriteList = arcade.SpriteList()
        self._death_slist.append(di)
        self._death_player: MediaPlayer | None = None
        self._game_over = arcade.Text(
            text="GAME OVER", x=di.center_x, y=di.center_y - 300,
            color=color.RED, font_size=60,
            font_name=assets.theme.font_coach_name,
            width=700, anchor_y="center", anchor_x="center")

        self._music_player: MediaPlayer | None = None
        self._background_music = arcade.load_sound(
            self.assets.theme.background_music)
        self.music_playing = False

        # volume / menu
        self.coach_volume: float = 0.7
        self.music_volume: float = 0.2
        self.current_music_volume = self.music_volume
        self.menu_visible: bool = True
        self._menu_p: UIBoxLayout | None = None
        self._menu_h: UIBoxLayout | None = None
        self._menu_move: UILabel | None = None
        self._menu_spd: UILabel | None = None
        self._menu_pause: UILabel | None = None
        self.open_menu_panel()

        # sound toggle
        self.sound = sound

    @staticmethod
    def _vis(panel: UIBoxLayout | None,
             header: UIBoxLayout | None, visible: bool) -> None:
        """Helper that safely hides or displays a panel.

        Args:
            panel (UIBoxLayout | None): Panel object itself.
            header (UIBoxLayout | None): Panel title.
            visible (bool): Visible toggle.
        """
        if panel is not None:  # check panel exist
            panel.visible = visible
        if header is not None:  # same for header
            header.visible = visible

    @staticmethod
    def _in_circle(mousex: float, mousey: float,
                   center_x: float, center_y: float, rad: float) -> bool:
        """Helper function that calculates if a click was in the radius of a
        Circle (hub or connection) on the map.

        Args:
            mousex (float): Mouse x position.
            mousey (float): Mouse y position.
            center_x (float): Circle center x position.
            center_y (float): Circle center y position.
            rad (float): Radius of the Circle

        Returns:
            bool: `True` if mouse position was within circle radius
                  else `False`
        """
        # build triangle diff mouse and circle center if hipotenuse
        # shorter than radius we are in the circle.
        # a quadrat + b quadrat = c quadrat lol
        return (mousex - center_x) ** 2 + (mousey - center_y) ** 2 < rad ** 2

    def _play(self, snd: arcade.Sound, vol: float,
              pitch: float = 1.0) -> MediaPlayer | None:
        """Creates a MediaPlayer and plays passed sound file.

        Args:
            snd (arcade.Sound): Sound to be played.
            vol (float): Sound Volume (0.0 to 1)
            pitch (float, optional): Pitch (Playback Speed).
                                     Defaults to 1.0.

        Returns:
            r (MediaPlayer | None): Returns `MediaPlayer` object
                                    playing the passed Sound.
        """
        if not self.sound:
            return
        splayer = arcade.play_sound(snd, volume=min(vol, 1.0))  # max 1.0
        if splayer:
            splayer.pitch = min(pitch, 5.0)  # safety max 5.0
        return splayer

    def _stop_coach_player(self) -> None:
        """Stops coach sound playback, and clears current coach `MediaPlayer`.
        """
        if self._coach_player is not None:
            try:
                self._coach_player.pause()
                self._coach_player.delete()
            except Exception:
                pass
            self._coach_player = None

    def on_draw(self) -> None:
        """Override of the on_draw method inherited from View.

        Gets called when draw() is used on class instances.
        """
        self.clear()
        self._bg_list.draw()
        if not self._cheating:  # dont render map if cheat
            self.renderer.draw()
        self.manager.draw()
        self.manager_left.draw()
        if self.coach_visible:
            self._coach_slist.draw()
            self._twriter_txt.draw()
        if self._cheating:
            self._death_slist.draw()
            self._game_over.draw()

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        """Override of the on_key_press() method inherited from View.

        As the name indicates it is called on key press.

        Args:
            symbol (int): ID of the pressed key
            modifiers (int): Modifiers (Key combo etc)
                             Unused for our purposes
        """
        if symbol == arcade.key.SPACE:
            if not self.anim_started:
                self.anim_started = True
                self.renderer.do_move()
            elif self.renderer.paused:
                self.renderer.paused = False
                self.renderer.do_move()
            else:
                self.renderer.paused = True
        elif symbol in (arcade.key.INSERT, arcade.key.HOME):
            self.coach_visible = not self.coach_visible  # simple toggle
            if self.coach_visible:
                self.open_coach_panel()
            else:
                self._vis(self._coach_panel, self._coach_hdr, False)
        elif symbol == arcade.key.NUM_1:
            self.menu_visible = not self.menu_visible
            if self.menu_visible:
                self.open_menu_panel()
            else:
                self._vis(self._menu_p, self._menu_h, False)
        elif symbol == arcade.key.ESCAPE:
            print("Goodbye !")
            arcade.exit()

    def on_mouse_press(self, x: int, y: int,
                       button: int, modifiers: int) -> None:
        """Override of the on_mouse_draw() method inherited from View.

        Args:
            x (int): Mouse x pos
            y (int): Mouse y pos
            button (int): Mouse button id
            modifiers (int): Modifiers (eg other key pressed)
        """
        if button != 1:  # if not left click return
            return
        for hub, pos in self.renderer.hub_coords.items():
            if self._in_circle(x, y, pos[0], pos[1], pos[2]):
                self.current_hub, self.current_conn = hub, None
                self._prev_count = -1
                return
        for conn, pos in self.renderer.connection_coords.items():
            if self._in_circle(x, y, pos[0], pos[1], pos[2]):
                self.current_conn, self.current_hub = conn, None
                self._prev_count = -1
                return

    def on_mouse_drag(self, x: int, y: int, dx: int, dy: int,
                      buttons: int, modifiers: int) -> None:
        """Override of the on_mouse_drag() method inherited from View.

        Args:
            x (int): Mouse x pos
            y (int): Mouse y pos
            dx (int): Mouse x direction (changes since drag started)
            dy (int): Mouse y direction (changes since drag started)
            buttons (int): Mouse button id
            modifiers (int): Modifiers (eg other key pressed)
        """
        if buttons == arcade.MOUSE_BUTTON_RIGHT:
            self.renderer.CE_X += dx
            self.renderer.CE_Y += dy

    def on_mouse_scroll(self, x: int, y: int,
                        scroll_x: int, scroll_y: int) -> None:
        """Override of the on_mouse_scroll() method inherited from View.

        Args:
            x (int): x position of the Mouse
            y (int): y position of the Mouse
            scroll_x (int): scroll steps (x) since last call
            scroll_y (int): scroll steps (y) since last call
        """
        step = -5 if scroll_y >= 0 else 5
        for _ in range(abs(scroll_y)):
            old = self.renderer.scale
            if scroll_y < 0:
                self.renderer.scale = max(old - step, 20)
            else:
                self.renderer.scale = min(old - step, 200)
            r = self.renderer.scale / old
            self.renderer.CE_X = int(x + (self.renderer.CE_X - x) * r)
            self.renderer.CE_Y = int(y + (self.renderer.CE_Y - y) * r)

    def on_update(self, delta_time: float) -> None:
        """Override of the on_update() method inherited from View
           Runs every Frame.

        Args:
            delta_time (float): Time since last frame.
        """
        self._bg_sprite.update_animation(delta_time)
        self._coach_slist.update_animation(delta_time)
        if self._cheating:
            self._death_slist.update_animation(delta_time)
        self.renderer.update_renderer(delta_time)
        self._handle_cheat(delta_time)
        self._update_coach()
        self.step_tipewriter()
        self._update_info()
        self._refresh_panel()
        self._update_menu()
        if not self._cheating:
            self._start_music()

    def _start_music(self) -> None:
        """Helper to start background music playback."""
        if not self.music_playing:
            self._music_player = self._play(self._background_music,
                                            self.music_volume, 1)
            self.music_playing = True
        elif (self._music_player
              and not self._music_player.playing):
            self.music_playing = False
        elif (self.music_playing
              and self._music_player
              and self.music_volume != self.current_music_volume):
            self._music_player.volume = self.music_volume
            self.current_music_volume = self.music_volume

    def _handle_cheat(self, dt: float) -> None:
        """Called if a cheat is detected, displays special cheat screen,

        plays death sounds and updates coach message accordingly

        Coach window will be opened if it was not already.

        Cheat Error Message is printed to the terminal.

        Args:
            dt (float): Delta Time passed from on_update()
        """
        if self.renderer.cheat_detected and not self._cheating:
            if self.music_playing and self._music_player:
                try:
                    self._music_player.pause()  # stop bg music
                    self._music_player.delete()
                except Exception:
                    pass
                self._music_player = None
                self.music_playing = False
            self._cheating = True
            self._cheat_countdown = 22.0  # 22 second countdown (len of music)
            self._death_player = self._play(
                self.assets.death_sound, self.music_volume)
            self._cheat_msg = self.renderer.cheat_message
            self.renderer.cheat_detected = False
            if not self.coach_visible:
                self.coach_visible = True
                self.open_coach_panel()
            self._stop_coach_player()
            self._coach_player = self._play(
                self.assets.voice_lines[4], self.coach_volume, 1.0)
            print(f"\033[31m[CHEATING]\033[0m {self._cheat_msg}")
        if self._cheating:
            self._cheat_countdown -= dt
            secs = max(0, int(self._cheat_countdown) + 1)
            self._twriter_txt.text = self.assets.theme.coach_cheat_text.format(
                secs=secs)
            self._twriter_txt.color = color.ORANGE
            if self._cheat_countdown <= 0:
                sys.exit(1)

    def _build_stat_row(self, text: str, image: arcade.Texture | None = None,
                        text_color: arcade.types.Color = color.WHITE,
                        height: int = 30) -> UIBoxLayout:
        """Helper method that builds a stat row for moves
        made by the turn input, text is aligned left.

        Args:
            text (str): Description of the move type.
            image (arcade.Texture | None, optional): Move type icon.
                                                     Defaults to None.
            text_color (arcade.types.Color, optional): Text color for
                                                       the description.
                                                       Defaults to color.WHITE.
            height (int, optional): Height of the stat row. Defaults to 30.

        Returns:
            UIBoxLayout: The fully built stat row.
        """
        row = UIBoxLayout(vertical=False,
                          height=height, size_hint=(1, None))
        row_wrapper = UIBoxLayout(height=height,
                                  size_hint=(1, None), space_between=5)
        if image is not None:
            row.add(UIImage(texture=image, height=height,
                            width=height + height // 3)).with_padding(right=10)
        row.add(self.builder.label(
            text,
            text_color=text_color))
        row.add(UIWidget(size_hint=(1, 1)))  # good old empty widget trick
        # to force text left.
        row_wrapper.add(row.with_padding(top=5))
        row_wrapper.add(UIBoxLayout(
            height=2, size_hint=(1, None)
            ).with_background(color=color.BLACK))
        return row_wrapper

    def _open_win_window(self) -> None:
        """Opens the win / stat window shown once all turns have been executed.
        """
        self.manager.clear()
        self.anchor.clear()
        win_panel = self.builder.info_panel(space=10, height=350, width=400)
        row_brilliant = self._build_stat_row(f"Best: {self.renderer.best}",
                                             self.assets.hint_icon(1))
        win_panel.add(row_brilliant)
        row_divergence = self._build_stat_row(
            f"Divergence: {self.renderer.divergence}",
            self.assets.hint_icon(2))
        win_panel.add(row_divergence)
        row_forced = self._build_stat_row(
            f"Forced: {self.renderer.forced}",
            self.assets.hint_icon(3))
        win_panel.add(row_forced)
        row_priority_missed = self._build_stat_row(
            f"Missed Priority Paths: {self.renderer.non_prio}",
            self.assets.hint_icon(4))
        win_panel.add(row_priority_missed)
        row_blunder = self._build_stat_row(
            f"Blunders: {self.renderer.blunder}",
            self.assets.hint_icon(0))
        win_panel.add(row_blunder)
        stat_label = self.builder.label(
            f"Total Drone Moves: {self.renderer.total_drone_moves}\n"
            ).with_padding(top=10)
        stat_label_2 = self.builder.label(
            f"Total Turns: {self.renderer.turn_idx}"
            ).with_padding(top=10)
        end_label = self.builder.label(
            "Simulation Completed !",
            text_color=color.GREEN, font_size=12)
        end_label_2 = self.builder.label(
            "Please restart the program to replay !",
            text_color=color.ORANGE, font_size=12)
        win_panel.add(stat_label)
        win_panel.add(stat_label_2)
        win_panel.add(end_label)
        win_panel.add(end_label_2)

        def _close() -> None:
            sys.exit(1)

        header = self.builder.title_bar("Stat Panel",
                                        width=400, on_close=_close)
        self.left_anchor.add(header, align_y=175 + 15)
        self.left_anchor.add(win_panel,
                             anchor_x="center",
                             anchor_y="center")
        self.manager_left.add(self.anchor)
        self.manager_left.enable()

    def _handle_win(self) -> None:
        """Runs once all turns have been completed

        does a final check (cheat)
        to ensure all drones made it to the destination !
        """
        lost_drones = [d for d in self.renderer.map.drones
                       if d.current_hub.dist_from_end > 0]
        move_score = self.renderer.turn_idx
        if len(lost_drones) > 0:  # check all drones arrived
            self.renderer.cheat_detected = True
            self.renderer.cheat_message = (
                f"Some drones didnt make it to the end !"
                f"{[(f'D{d.id}', d.current_hub.name) for d in lost_drones]}")
        else:  # update coach message and render win window !
            self.won = True
            divergence = self.renderer.divergence + self.renderer.blunder
            txt, sound, tc = self.assets.theme.coach_rate_win(
                self.best_moves, move_score, divergence > 0)
            if self._coach_text != txt:
                self._coach_text = txt
                self._twriter_target = txt
                self._twriter_idx = 0
                self._twriter_color = tc
                self._twriter_txt.font_size = 7
                self._stop_coach_player()
                self._coach_player = self._play(
                    sound,
                    self.music_volume,
                    1.0)
            self._open_win_window()

    def _update_coach(self) -> None:
        """Updates coach message and plays according sound
        if coach window is open.
        """
        if self._cheating:
            return
        anim = self.renderer.current_drone
        if anim is None:
            if (not self.won and self.renderer.turn_idx
               >= len(self.renderer.turns)):
                self._handle_win()
            return
        if not self.coach_visible:
            return
        did = f"D{anim.drone.id}"
        tgt = (anim.target_obj.name
               if isinstance(anim.target_obj, DroneHub)
               else f"connection {anim.target_obj.id}")
        txt = self.assets.theme.coach_line(anim.move_quality, did, tgt)
        tc = self.assets.theme.coach_color(anim.move_quality)
        if self._coach_text != txt:
            self._coach_text = txt
            self._twriter_target = txt
            self._twriter_idx = 0
            self._twriter_color = tc
            self._stop_coach_player()
            mq = anim.move_quality
            if mq == 4:
                mq = 2
            self._coach_player = self._play(
                self.assets.voice_lines[mq],
                self.coach_volume,
                max(min(self.renderer.render_speed + 0.6, 3.0), 1.0))

    def step_tipewriter(self) -> None:
        """Updates coach text by incrementing coach message index every frame
        to give a typewriter effect.
        """
        if self._cheating or self._twriter_idx >= len(self._twriter_target):
            return
        self._twriter_idx += 2
        self._twriter_txt.text = self._twriter_target[:self._twriter_idx]
        self._twriter_txt.color = self._twriter_color

    def _update_info(self) -> None:
        """Updates Turn info text (Current turn idx, Current sub turn idx)."""
        r = self.renderer
        if self.info_turn is None:
            self.info_turn = self.builder.label(
                f"Turn {r.turn_idx} / {len(r.turns)}")
            self.info_sub_turn = self.builder.label(
                f"Sub Turn {r.sub_turn_idx}"
                f" / {len(r.turns[r.turn_idx])}")
            self.left_anchor.add(self.info_turn,
                                 anchor_x="left", anchor_y="bottom",
                                 align_x=10, align_y=40)
            self.left_anchor.add(self.info_sub_turn,
                                 anchor_x="left", anchor_y="bottom",
                                 align_x=10, align_y=10)
            self.manager_left.add(self.left_anchor)
            self.manager_left.add(self.drone_anchor)
        else:
            self.info_turn.text = f"Turn {r.turn_idx} / {len(r.turns)}"
            if r.turn_idx < len(r.turns) and self.info_sub_turn:
                self.info_sub_turn.text = (
                    f"Sub Turn {r.sub_turn_idx}"
                    f" / {len(r.turns[r.turn_idx])}")
            elif self.info_sub_turn:
                self.info_sub_turn.text = ""

    def _refresh_panel(self) -> None:
        """Updates the panel of either selected connection or selected hub
        IF they are open.
        """
        if self.current_conn is not None:
            obj: DroneHub | DroneConnection = self.current_conn
            self.current_hub = None
        elif self.current_hub is not None:
            obj = self.current_hub
            self.current_conn = None
        else:  # no panel open
            return
        count = len(obj.current_occupants)
        if count != self._prev_count:
            self._prev_count = count
            if self.current_conn is not None:
                # here we must reopen since we cant simply update
                # scroll area
                self._open_conn_panel(self.current_conn, count > 0)
            elif self.current_hub is not None:
                self._open_hub_panel(self.current_hub, count > 0)
            return
        self._refresh_drone()

    def _refresh_drone(self) -> None:
        """Updates the info of currently selected and
        opened Drone Info Panel."""
        d = self.current_drone
        if d is None:
            return
        if self._drone_pos_txt is not None:
            pos = (f"Connection {d.current_connection.id}"
                   if d.current_connection else d.current_hub.name)
            self._drone_pos_txt.text = f"Position: {pos}"
        if self.drone_dist_txt is not None:
            if d.current_hub is not None:
                pos = (f"Distance from end: {d.current_hub.dist_from_end}")
                self.drone_dist_txt.text = pos
        if self._drone_status_txt is not None:
            self._drone_status_txt.text = (
                str(d.status).removeprefix("DroneState."))

    def _update_menu(self) -> None:
        """Updates menu text, such as when the next move occurs,
        or the user pauses the playback.
        """
        if not self.menu_visible:
            return
        if self._menu_move is not None:
            self._menu_move.text = self._move_text()
        if self._menu_pause is not None:
            if self.renderer.paused:
                self._menu_pause.text = "Paused: True"
                self._menu_pause._label.color = color.RED
            elif self.anim_started:
                self._menu_pause.text = "Paused: False"
                self._menu_pause._label.color = color.GREEN
            else:
                self._menu_pause.text = "Press 'Space' to start !"
                self._menu_pause._label.color = color.GREEN

    def _move_text(self) -> str:
        """Helper to format the current move text, Idle if no
        current move being executed.

        Returns:
            str: Turn description or 'Idle...' if playback has not started.
        """
        curr_d = self.renderer.current_drone
        if curr_d is None:
            return f"Turn {self.renderer.turn_idx}: Idle..."
        did = f"D{curr_d.drone.id}"
        tgt = (curr_d.target_obj.name if isinstance(curr_d.target_obj,
                                                    DroneHub)
               else f"Connection {curr_d.target_obj.id}")
        return f"Move: Drone{did} to {tgt}"

    def _open_hub_panel(self, hub: DroneHub, occ: bool) -> None:
        """Opens hub info panel listing current drone occupants aswell as
        hub name, zone type and capacity.

        Args:
            hub (DroneHub): Drone hub instance to draw info about.
            occ (bool): Boolean that represents if the hub is occupied,
                        this determines Panel height.
        """
        self.manager.clear()
        self.anchor.clear()
        self.current_hub = hub
        extra = min(len(hub.current_occupants) * 46 + 10, 140) if occ else 0
        h = 110 + extra  # space for scroll area
        panel = self.builder.info_panel(height=h)
        panel.add(self.builder.label(f"Type: {hub.zone_type}"))
        cl, cb = self.builder.capacity_row(
            len(hub.current_occupants), hub.max_drones)
        self._cap_label, self._cap_bar = cl, cb
        panel.add(cl)
        panel.add(cb)
        self._prev_count = len(hub.current_occupants)
        if occ:
            panel.add(self.builder.drone_scroll_list(
                hub.current_occupants, self._on_drone_click))

        def _close() -> None:
            """Close function passed to the header,
            clears manager and current_hub if called.
            """
            self.current_hub = None
            self._cap_label = self._cap_bar = None
            self.manager.clear()
            self.manager.disable()

        hdr = self.builder.title_bar(hub.name, int(panel.width), _close)
        self.anchor.add(hdr, anchor_x="right", anchor_y="top",
                        align_x=-10, align_y=-10)
        self.anchor.add(panel, anchor_x="right", anchor_y="top",
                        align_x=-10, align_y=-40)
        self.manager.add(self.anchor)
        self.manager.enable()

    def _open_conn_panel(self, conn: DroneConnection, occ: bool) -> None:
        """Opens connection panel listing:

        - Current Occupants
        - Capacity
        - Source and Destination Hub names.

        Args:
            conn (DroneConnection): Drone connection instance to draw
                                    info about.
            occ (bool): Boolean that represents if the connection is occupied.
                        This determines window height.
        """
        self.manager.clear()
        self.anchor.clear()
        self.current_conn = conn
        extra = min(len(conn.current_occupants) * 46 + 10, 140) if occ else 0
        h = 130 + extra
        panel = self.builder.info_panel(height=h)
        panel.add(self.builder.label(
            f"Source: {conn.src.name}", font_size=12))
        panel.add(self.builder.label(
            f"Destination: {conn.dest.name}", font_size=12))
        cap_lbl, cap_bar = self.builder.capacity_row(
            len(conn.current_occupants), conn.max_drones)
        self._cap_label, self._cap_bar = cap_lbl, cap_bar
        panel.add(cap_lbl)
        panel.add(cap_bar)
        self._prev_count = len(conn.current_occupants)
        if occ:
            panel.add(self.builder.drone_scroll_list(
                conn.current_occupants, self._on_drone_click))

        def _close() -> None:
            self.current_conn = None
            self._cap_label = self._cap_bar = None
            self.manager.clear()
            self.manager.disable()

        hdr = self.builder.title_bar(
            f"Connection {conn.id}", int(panel.width), _close)
        self.anchor.add(hdr, anchor_x="right", anchor_y="top",
                        align_x=-10, align_y=-10)
        self.anchor.add(panel, anchor_x="right", anchor_y="top",
                        align_x=-10, align_y=-40)
        self.manager.add(self.anchor)
        self.manager.enable()

    def _on_drone_click(self, drone: Drone) -> None:
        """Function passed when building drone list (Scrollable Area)
        Opens the DroneInfo window when called.

        Args:
            drone (Drone): Drone instance to draw info about.
        """
        self.current_drone = None  # clear potential prev drone
        self.drone_anchor.clear()
        self._drone_window = self._drone_hdr = None  # seems weird
        # but this just clears both vars.
        win = self.builder.info_panel(width=300, height=200)
        img = UIImage(texture=self.drone_profiles[drone][0],
                      height=80, width=80)
        win.add(img.with_border(color=self.assets.theme.panel_border))
        win.add(self.builder.label(
            f"- {self.drone_profiles[drone][1]} -",
            text_color=color.GOLD, font_size=12))
        pos = (f"Connection {drone.current_connection.id}"
               if drone.current_connection else drone.current_hub.name)
        pl = self.builder.label(f"Position: {pos}", font_size=12)
        self._drone_pos_txt = pl
        win.add(pl)
        dist_l = self.builder.label(
                f"Distance from end: {drone.current_hub.dist_from_end}",
                font_size=12)
        self.drone_dist_txt = dist_l
        win.add(dist_l)
        sl = self.builder.label(
            str(drone.status).removeprefix("DroneState."), font_size=12)
        self._drone_status_txt = sl
        win.add(sl)
        self.current_drone = drone
        hdr = self.builder.title_bar(
            f"Drone {drone.id}", int(win.width), self._close_drone)
        self._drone_hdr, self._drone_window = hdr, win
        self.drone_anchor.add(hdr, anchor_x="right", anchor_y="top",
                              align_x=-320, align_y=-10)
        self.drone_anchor.add(win, anchor_x="right", anchor_y="top",
                              align_x=-320, align_y=-40)

    def _close_drone(self) -> None:
        """Helper function that clears all drone related variables
        when the close button is pressed.
        """
        self.current_drone = None
        self._drone_pos_txt = self._drone_status_txt = None
        if self._drone_hdr is not None:
            self._drone_hdr.visible = False
        if self._drone_window is not None:
            self._drone_window.visible = False

    def open_coach_panel(self) -> None:
        """Builds the coach panel with Coach profile picture
        and his text box.
        """
        if not self._coach_intro:
            self._coach_intro = True
            self._stop_coach_player()  # safety clear
            self._coach_player = self._play(
                self.assets.voice_lines[5], self.coach_volume,
                self.renderer.render_speed + 0.6)
        if self._coach_panel is not None:
            self._vis(self._coach_panel, self._coach_hdr, True)
            return
        pnl = UIBoxLayout(width=300, height=290, size_hint=None,
                          space_between=5
                          ).with_padding(top=160, left=10, right=10, bottom=10)
        pnl.with_background(color=self.assets.theme.panel_bg)
        pnl.with_border(width=3, color=self.assets.theme.panel_border)
        cb = UIBoxLayout(width=270, height=110, size_hint=None)
        cb.with_background(color=arcade.color.GRAY)
        cb.with_border(width=2, color=arcade.color.BLACK)
        pnl.add(cb)

        def _close() -> None:
            """Hides coach panel. No clearing needed since unlike
            hub or connection panel there arent any elements that
            need full rebuilding on change.
            """
            self.coach_visible = False
            self._vis(self._coach_panel, self._coach_hdr, False)

        hdr = self.builder.title_bar(
            self.assets.theme.coach_window_title, 300, _close)
        self._coach_hdr, self._coach_panel = hdr, pnl
        self.left_anchor.add(hdr, anchor_x="left", anchor_y="top",
                             align_x=10, align_y=-10)
        self.left_anchor.add(pnl, anchor_x="left", anchor_y="top",
                             align_x=10, align_y=-40)

    def open_menu_panel(self) -> None:
        """Opens the main menu panel with:

        - Turn info
        - Replay speed buttons
        - Usage hints
        - Volume Sliders for coach and music.
        """
        if self._menu_p is not None:  # no need to rebuild just show.
            self._vis(self._menu_p, self._menu_h, True)
            return
        panel = self.builder.info_panel(width=300, height=320, space=8)
        ml = self.builder.label(self._move_text(), font_size=11)
        self._menu_move = ml
        panel.add(ml)
        sl = self.builder.label(
            f"Replay Speed: {self.renderer.render_speed:.1f}", font_size=12)
        self._menu_spd = sl
        panel.add(sl)
        row = UIBoxLayout(vertical=False, size_hint=(1, None), height=35)
        dec = UIFlatButton(text="-", width=110, height=30)
        dec.with_background(color=color.BLACK)
        dec.with_border(color=self.assets.theme.panel_border)

        @dec.event("on_click")
        def _dec(e: object) -> None:
            """On call halves replay speed.

            Args:
                e (object): Unused but required by arcade.
            """
            self.renderer.render_speed = max(
                0.1, round(self.renderer.render_speed // 2, 1))
            if self._menu_spd:
                self._menu_spd.text = (
                    f"Replay Speed: {self.renderer.render_speed:.1f}")

        inc = UIFlatButton(text="+", width=110, height=30)
        inc.with_background(color=color.BLACK)
        inc.with_border(color=self.assets.theme.panel_border)

        @inc.event("on_click")
        def _inc(e: object) -> None:
            """Doubles replay speed on call.

            Args:
                e (object): Unused but required by arcade.
            """
            self.renderer.render_speed = min(
                20.0, round(self.renderer.render_speed * 2, 1))
            if self._menu_spd:
                self._menu_spd.text = (
                    f"Replay Speed: {self.renderer.render_speed:.1f}")

        row.add(dec)
        row.add(UIWidget(size_hint=(1, 1)))
        row.add(inc)
        panel.add(row)
        panel.add(self.builder.label("Music Volume", font_size=12))
        ms = UISlider(min_value=0, max_value=100,
                      value=int(self.music_volume * 100),
                      size_hint=(0.95, None))

        @ms.event("on_change")
        def _mv(e: object) -> None:
            """Function called when music volume slider is moved

            Args:
                e (object): Unused but required by arcade.
            """
            self.music_volume = ms.value / 100.0
            if self._death_player:
                try:
                    self._death_player.volume = self.music_volume
                except Exception:
                    pass

        panel.add(ms)
        panel.add(self.builder.label("Coach Volume", font_size=12))
        cs = UISlider(min_value=0, max_value=100,
                      value=int(self.coach_volume * 100),
                      size_hint=(0.95, None))

        @cs.event("on_change")
        def _cv(e: object) -> None:
            """Function called when coach volume slider is moved

            Args:
                e (object): Unused but required by arcade.
            """
            self.coach_volume = cs.value / 100.0  # div by 100 since
            # volume is 0.0 to 1
            if self._coach_player:
                try:
                    self._coach_player.volume = self.coach_volume
                except Exception:
                    pass

        panel.add(cs)
        pl = UILabel(text="Paused: False", width=260, height=20,
                     text_color=color.GREEN,
                     font_name=self.assets.theme.font_ui_name, font_size=14)
        self._menu_pause = pl
        panel.add(pl)
        panel.add(self.builder.label("Space to Pause / Start",
                                     text_color=color.BLACK, font_size=12))
        panel.add(self.builder.label("Home or Insert to toggle Coach",
                                     text_color=color.BLACK, font_size=12))
        panel.add(self.builder.label("Numpad 1 to open Menu",
                                     text_color=color.BLACK, font_size=12))

        def _close() -> None:
            """Close function passed to header, hides the menu when called.
            """
            self.menu_visible = False
            self._vis(self._menu_p, self._menu_h, False)

        hdr = self.builder.title_bar("Menu", 300, _close)
        self._menu_h, self._menu_p = hdr, panel
        self.left_anchor.add(hdr, anchor_x="left", anchor_y="top",
                             align_x=10, align_y=-340)
        self.left_anchor.add(panel, anchor_x="left", anchor_y="top",
                             align_x=10, align_y=-370)


def visualize(dmap: DroneMap, turns: list[list[str]],
              algo: Algorithm, best_moves: int = -1,
              theme: AssetTheme | None = None,
              sound: bool = False) -> None:
    """Visualizer for the Fly-In project, when called it will open
    an arcade window with a fun visual representation of the parsed map
    and algorithm solve animation. Cheat detection included ;-)

    Args:
        dmap (DroneMap): DroneMap instance, the serialized representation of
                         the chosen map.
        turns (list[list[str]]): 2d array of actions performed
                                 by the algorithm to solve the map.
        algo (Algorithm): Algorithm class instance, used to rate actions.
        best_moves (int, optional): Number of turns performed by the algorithm
                                    to solve the map. Defaults to -1.
        theme (AssetTheme | None, optional): Optional Custom theme for
                                             the Visualizer.
                                             Defaults to standard theme
                                             if None.
        sound (bool, optional): Sound toggle, defaults to false.
    """
    w, h, scale = 1280, 720, 0.9
    for m in get_monitors():
        if m.is_primary:
            w, h = m.width, m.height
            break
    else:
        h = max(m.height for m in get_monitors())
        w = max(m.width for m in get_monitors())
    w, h = int(w * scale), int(h * scale)
    window = Window(w, h, WINDOW_TITLE)
    assets = LoadedAssets(theme or AssetTheme())
    game = UIOverlay(dmap, w, h, turns, algo, assets, best_moves, sound)
    window.show_view(game)
    arcade.run()
