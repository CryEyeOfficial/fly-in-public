"""MapRenderer  map drawing, drone animation, and move dispatch."""

import math

import arcade
import arcade.shape_list
from arcade import color
from arcade.types import Color as AColor

from ..algo import Algorithm
from ..colors import Color
from ..mapping import Drone, DroneConnection, DroneHub, DroneMap, DroneState
from ..parsing import ZoneType
from .themes import LoadedAssets
import time
import pyglet.graphics

_RAINBOW: list[AColor] = [
    color.RED, color.ORANGE, color.YELLOW,
    color.GREEN, color.BLUE, color.PURPLE,
]
_HEX6: list[tuple[float, float]] = [
    (0.0, 1.0), (-0.866, 0.5), (-0.866, -0.5),
    (0.0, -1.0), (0.866, -0.5), (0.866, 0.5),
]


class DroneAnimation:
    """Wrapper Class to track Animation of currently drawing Drone."""

    def __init__(self, drone: Drone,
                 start: DroneHub | DroneConnection,
                 target_obj: DroneHub | DroneConnection,
                 move_quality: int) -> None:
        self.start = start
        self.target_obj = target_obj
        self.drone = drone
        self.progress: float = 0.0
        self.move_quality = move_quality


class MapRenderer:
    """Wrapper class for All non UI related rendering."""
    def __init__(self, dmap: DroneMap, m_width: int, m_height: int,
                 turns: list[list[str]], algo: Algorithm,
                 assets: LoadedAssets) -> None:
        """Wrapper class constructor, handles non UI related rendering.

        Args:
            dmap (DroneMap): The serialized drone map, we use it to
                             move the drones on the map and thus are able
                             to detect cheating.
            m_width (int): Monitor width in pixels
            m_height (int): MOnitor height in pixels
            turns (list[list[str]]): 2d array of algorithm moves
                                     to solve the map.
            algo (Algorithm): Algorithm class used to rate moves executed.
            assets (LoadedAssets): assets loaded based on theme.
        """
        self.map = dmap
        self.M_WIDTH = m_width
        self.M_HEIGHT = m_height
        self.W_WIDTH = m_width
        self.W_HEIGHT = m_height
        self.CE_X: int = m_width // 2
        self.CE_Y: int = m_height // 2
        self.scale: int = 50
        self.spread: int = 2
        self.assets = assets

        self.hub_coords: dict[DroneHub, tuple[float, float, float]] = {}
        self.connection_coords: dict[
            DroneConnection, tuple[float, float, float]] = {}
        self.colors_outlines: dict[ZoneType, AColor] = {
            ZoneType.BLOCKED: color.ALABAMA_CRIMSON,
            ZoneType.NORMAL: color.BLUE,
            ZoneType.RESTRICTED: color.ORANGE,
            ZoneType.PRIORITY: color.YELLOW,
        }

        self.drone_sprite: arcade.TextureAnimationSprite = \
            arcade.load_animated_gif(assets.theme.drone_gif)
        self.hint_sprite: arcade.Sprite = arcade.Sprite()
        self.drone_sprite.height = self.scale * 0.9
        self.drone_sprite.width = self.scale * 0.9
        self.sprite_list: arcade.SpriteList = arcade.SpriteList()

        self.current_drone: DroneAnimation | None = None
        self.turns = turns
        self.turn_idx: int = 0
        self.sub_turn_idx: int = 0
        self.total_drone_moves: int = 0
        self.drones_moved_this_round: list[Drone] = []

        self.divergence: int = 0
        self.non_prio: int = 0
        self.best: int = 0
        self.blunder: int = 0
        self.forced: int = 0
        self.algo = algo
        self.render_speed: float = 0.4
        self.cheat_detected: bool = False
        self.cheat_message: str = ""
        self.paused: bool = False

        self.text_connections: dict[DroneConnection, arcade.Text] = {}
        self.text_hubs: dict[DroneHub, arcade.Text] = {}
        self.text_batch_h = pyglet.graphics.Batch()  # all hub text
        self.text_batch_c = pyglet.graphics.Batch()  # all conn text
        self._label_scale: int = self.scale
        self.last_zoom_time: float = 0
        self.zooming = False

    def _refresh_label_font_sizes(self) -> None:
        """Refreshes hub and connection panels occupancy text when zoom occurs.

        A slight delay is applied to help performance.
        """
        if time.monotonic() - self.last_zoom_time < 0.1:
            return
        for lbl in self.text_connections.values():
            lbl.font_size = self.scale // 10
        for lbl in self.text_hubs.values():
            lbl.font_size = self.scale // 5
        self._label_scale = self.scale
        self.zooming = False

    @staticmethod
    def convert_color(base_color: Color) -> AColor:
        """Converts from the Color enum used for pydantic
        model in parsing to an arcade color.

        Args:
            base_color (Color): Color enum representing a color

        Returns:
            AColor: Arcade Color (tuple with 4 ints -> ARGB)
        """
        bad = {"darkred": "dark_red"}  # the only color that wasnt
        # the same lowercase but is in one of the maps lol
        name = bad.get(base_color, base_color)
        return getattr(color, name.upper(), color.GRAY)

    def _coords(self, obj: DroneHub | DroneConnection
                ) -> tuple[float, float, float]:
        """Helper method that fetches the coordinates of
        either a hub or connection on the map.

        Notably used by `_in_circle()` to determine if a
        click was on a hub | connection.

        Args:
            obj (DroneHub | DroneConnection): Either a valid DroneHub
                                              or DroneConnection object.

        Returns:
            r (tuple[float, float, float]): tuple containing the x_position,
                                            y_position and radius in that order
                                            of the passed connection or hub.
        """
        if isinstance(obj, DroneConnection):
            return self.connection_coords[obj]
        return self.hub_coords[obj]

    def update_renderer(self, delta_time: float) -> None:
        """Updates the map render and sprites.

        For example if:

        - Zoom changed.
        - Center was moved
        - We are currently animating a drone moving.

        Args:
            delta_time (float): Delta time passed by overlays
                                on update method.
        """
        self.sprite_list.update_animation(delta_time)
        if self.zooming:
            self._refresh_label_font_sizes()
        anim = self.current_drone
        if anim is None:  # reset sprite scale.
            self.drone_sprite.width = self.scale * 0.9
            self.drone_sprite.height = self.scale * 0.9
            return
        start = self._coords(anim.start)
        end = self._coords(anim.target_obj)
        anim.progress = min(
            anim.progress + delta_time * self.render_speed, 1.0)
        self.drone_sprite.center_x = arcade.math.lerp(
            start[0], end[0], anim.progress)  # interpolation
        # float arg is relative distance from target. (interp factor)
        self.drone_sprite.center_y = arcade.math.lerp(
            start[1], end[1], anim.progress)
        s = 0.6 + 0.4 * math.sin(anim.progress * math.pi)
        base = self.scale * 0.9
        self.drone_sprite.width = base * s
        self.drone_sprite.height = base * s
        self.hint_sprite.texture = self.assets.hint_icon(anim.move_quality)
        self.hint_sprite.visible = 0.2 <= anim.progress <= 0.8
        self.hint_sprite.center_x = self.drone_sprite.center_x
        self.hint_sprite.center_y = (
            self.drone_sprite.center_y + (base * s) // 2)
        self.hint_sprite.width = (base * s) * 0.4
        self.hint_sprite.height = (base * s) * 0.4
        if anim.progress >= 1.0:
            self._finish_animation(anim)

    def _finish_animation(self, anim: DroneAnimation) -> None:
        """Cleans up after drone move animation is finished.
        Also moves the drone on the map for cheat detection

        Args:
            anim (DroneAnimation): DroneAnimation instance
                                   representing the drone we are animating.
        """
        if (isinstance(anim.start, DroneConnection)
           and anim.drone.current_connection):  # leave connection
            # only true if target is restricted.
            anim.drone.current_connection.leave_connection(anim.drone)
            anim.drone.current_connection = None
        else:  # we started at a hub.
            anim.drone.visited_hubs.add(anim.drone.current_hub)
            anim.drone.current_hub.leave_hub(anim.drone)
        if isinstance(anim.target_obj, DroneHub):
            anim.target_obj.enter_hub(anim.drone)
            anim.drone.current_hub = anim.target_obj
            if (isinstance(anim.start, DroneHub)
                    and anim.drone.current_connection is not None):
                anim.drone.status = DroneState.TRANSITING
            else:
                anim.drone.current_connection = None
                anim.drone.status = DroneState.IDLE
        else:  # target is a connection thus real target is restricted
            # drone must wait :P
            anim.target_obj.enter_connection(anim.drone)
            anim.drone.current_connection = anim.target_obj
            anim.drone.status = DroneState.WAITING_IN_TRANSIT
            anim.drone.cooldown = self.turn_idx + 1
        self.current_drone = None
        self.sub_turn_idx += 1
        # do next move in turn
        self.do_move()

    def do_move(self) -> None:
        """Executes the next drone move.
        """
        if self.paused:  # if paused dont do next move.
            # hide all drone sprites.
            self.sprite_list.visible = False
            return
        self.sprite_list.visible = True
        if self.turn_idx >= len(self.turns):
            self.sprite_list.clear()
            # clear sprite list in the end
            return
        turn = self.turns[self.turn_idx]
        if self.sub_turn_idx >= len(turn):
            self._advance_turn()
            return
        self._dispatch_sub_move(turn[self.sub_turn_idx])

    def _advance_turn(self) -> None:
        """Advances to the next turn, checks for cheating and moves
        all transiting drones out of their connection.
        """
        for d in self.map.drones:
            try:
                d.am_i_cheating(self.turn_idx)  # cheat check.
            except Exception as exc:
                self.cheat_detected = True
                self.cheat_message = str(exc)  # mypy forced.
                return
            if (d.status == DroneState.TRANSITING
                    and d.current_connection is not None):
                # here we then remove all drones from their transit connections
                # we do this only now to be able to check if connection limit
                # even for non restricted targets, was not overstepped.
                d.current_connection.leave_connection(d)
                d.current_connection = None
                d.status = DroneState.IDLE
        self.turn_idx += 1
        self.total_drone_moves += self.sub_turn_idx
        self.sub_turn_idx = 0
        self.drones_moved_this_round = []
        if self.turn_idx >= len(self.turns):
            self.sprite_list.clear()
            return
        self._dispatch_sub_move(self.turns[self.turn_idx][0])

    def _dispatch_sub_move(self, sub_move: str) -> None:
        """Dispatches and starts animation of a Drone sub move in
        a turn.

        Checks for various cheat cases such as:

        - Double move: The Drone moved twice in the same turn
        - Illegal moves: Target does not exist or is not reachable
                         from the current position.
        - Restricted Wait time Skipped: Drone moves into a restricted zone
                                        without waiting in the connection.

        We also assign a move rating here:

        - Blunder: The move chose a target that is further away dijkstra wise.
                   (whilst a cheaper move was possible)
        - Perfect: The move mirrors what our algorithm would have
                   chosen in that position.
        - Fork: The move is different than the algorithms move but has an equal
                Dijkstra cost.
        - Priority Skipped: The move chose a non priority zone when a priority
                            zone was available at the same Dijkstra cost.
        - Forced: The previous move moved the drone in a restricted zone
                  and the drone is now forced to move out of it.

        Args:
            sub_move (str): The move in its string representation eg: `D1-goal`
        """
        drone_id, move = sub_move.split("-", 1)
        try:
            drone_obj = next(
                d for d in self.map.drones if f"D{d.id}" == drone_id)
        except Exception:  # bad drone id
            self.cheat_detected = True
            self.cheat_message = (
                f"{move} is Illegal ! Bad drone id: {drone_id}")
            return
        if drone_obj in self.drones_moved_this_round:  # moved this turn.
            self.cheat_detected = True
            self.cheat_message = (
                f"{move} is Illegal ! Drone {drone_id} already moved "
                f"this turn ({self.turn_idx})")
            return
        if (drone_obj.status == DroneState.WAITING_IN_TRANSIT
           and drone_obj.current_connection):  # if the drone was waiting
            # connection wont be None
            start: DroneHub | DroneConnection = drone_obj.current_connection
            start_c = self.connection_coords[drone_obj.current_connection]
        else:  # else start must be a Hub
            start = drone_obj.current_hub
            start_c = self.hub_coords[drone_obj.current_hub]
        conn_names = [c.name for c in self.map.connections]
        if move in conn_names:
            conn_target = next(  # fetch all possible connections
                (c for c in self.map.connections if c.name == move), None)
            if conn_target:  # useless but mypy needed
                target: DroneHub | DroneConnection = conn_target
                rt = conn_target.get_destination(start.name)
                if not drone_obj.current_hub:  # cant move from
                    # a conn to a conn
                    self.cheat_detected = True
                    self.cheat_message = (
                        f"{move} is Illegal ! cant move there "
                        "from current connection !")
                    return
                if conn_target not in drone_obj.current_hub.connections:
                    self.cheat_detected = True
                    self.cheat_message = (
                        f"{move} is Illegal ! cant move "
                        f"there from current hub: "
                        f"{drone_obj.current_hub.name} !")
                    return
        else:  # target is a hub, perform cheat checks
            try:
                target = next(
                    h for h in self.map.hubs if h.name == move)
            except Exception:
                self.cheat_detected = True
                self.cheat_message = (
                    f"{move} is Illegal or badly parsed !")
                return
            rt = target
            if (target.zone_type == ZoneType.RESTRICTED and
               not drone_obj.status == DroneState.WAITING_IN_TRANSIT
               or drone_obj.cooldown > self.turn_idx):  # drone did not wait
                # -> cheat
                self.cheat_detected = True
                self.cheat_message = (
                    f"{move} is Illegal! Moved to restricted in 1 turn !")
                return
            elif (drone_obj.current_hub and
                  not target.zone_type == ZoneType.RESTRICTED):
                possible_dest = [c.get_destination(drone_obj.current_hub.name)
                                 for c in drone_obj.current_hub.connections]
                # weird seing this now i did not use next like above lol
                if target not in possible_dest:
                    self.cheat_detected = True
                    self.cheat_message = (
                        f"{move} is Impossible, no link between "
                        "target and dest !")
                    return
        if drone_obj.status == DroneState.WAITING_IN_TRANSIT:
            # drone was waiting for restricted thus forced.
            move_id = 3
            self.forced += 1
        else:
            best = self.algo.get_next_move(drone_obj)
            move_id = 1
            if isinstance(target, DroneHub) and isinstance(start, DroneHub):
                conn = next((c for c in start.connections
                             if c.get_destination(start.name) == target),
                            None)
                if conn is not None:
                    conn.enter_connection(drone_obj)
                    drone_obj.current_connection = conn
            if isinstance(rt, DroneHub) and rt in drone_obj.visited_hubs:
                print(f"\033[33m[BACKTRACKING]\033[0m {drone_id} "
                      f"revisited {rt.name} !")
                move_id = 0
                self.blunder += 1
            elif best is not None and best != rt:
                # rate move, if best was none
                # we are in a connection
                if (best.zone_type == ZoneType.PRIORITY
                        and rt.zone_type != ZoneType.PRIORITY
                        and (best.dist_from_end - rt.dist_from_end) <= 0.25):
                    # priority zone potentially skipped.
                    # kind of an unfair check thus no cheat trigger.
                    print(f"\033[33m[WARNING]\033[0m {drone_id} "
                          f"chose a non-priority zone ({rt.name}),"
                          f"when {best.name} was available !")
                    move_id = 4  # bit weird but needed for coach text line
                    self.divergence += 1
                    self.non_prio += 1
                elif 0 <= (best.dist_from_end - rt.dist_from_end) <= 0.25:
                    # 0.25 to remove rescoring factor that algo did.
                    # might make blunder nearly impossible its here to be safe.
                    move_id = 2
                    self.divergence += 1
                else:  # finally the blunder case
                    move_id = 0
                    self.blunder += 1
        if move_id == 1:  # if move id stayed one = best
            self.best += 1
        self.drones_moved_this_round.append(drone_obj)
        self.current_drone = DroneAnimation(
            drone_obj, start, target, move_id)
        self.drone_sprite.center_x = start_c[0]
        self.drone_sprite.center_y = start_c[1]
        if self.drone_sprite not in self.sprite_list:
            # only add the sprite once. this wont fire off after first move
            self.sprite_list.append(self.drone_sprite)
            drone_obj.status = DroneState.TRANSITING
        if self.hint_sprite not in self.sprite_list:
            # same for the hint sprite but here there can be more than 1
            self.sprite_list.append(self.hint_sprite)

    def draw(self) -> None:
        """This method will render the map every frame,
        skipping expensive calls
        when not needed such as text scaling.

        The method is specifically used to render the following things:

        - Map including Hubs Connections and lines relaying them.
        - Occupancy text on Hubs and Connections

        Note that I dont account for bad maps and there is no check

        to see if a hub and connection are overlayed (same position)
        """
        if self.scale != self._label_scale and not self.zooming:
            self.zooming = True
            self.last_zoom_time = time.monotonic()
        hubs = self.map.hubs
        median_x = sum(h.pos[0] for h in hubs) / len(hubs)
        median_y = sum(h.pos[1] for h in hubs) / len(hubs)
        r_out = self.scale // 3
        r_fill = r_out * 0.8
        cx = self.CE_X - median_x * self.scale
        cy = self.CE_Y - median_y * self.scale
        font = self.assets.theme.font_ui_name

        for conn in self.map.connections:  # build connections first
            # we will draw over them with the hubs.
            x1 = conn.src.pos[0] * self.spread * self.scale + cx
            y1 = conn.src.pos[1] * self.spread * self.scale + cy
            x2 = conn.dest.pos[0] * self.spread * self.scale + cx
            y2 = conn.dest.pos[1] * self.spread * self.scale + cy
            # spread variable here spreads out the cons some more.
            # same done for hubs
            arcade.draw_line(x1, y1, x2, y2, color.DARK_GRAY, 2)
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            rc = self.scale // 8
            self.connection_coords[conn] = (mx, my, rc)
            arcade.draw_circle_filled(mx, my, rc * 0.8,
                                      color=color.GRAY, num_segments=4)
            arcade.draw_circle_outline(mx, my, rc, border_width=rc * 0.1,
                                       color=color.ORANGE, num_segments=4)
            lbl = self.text_connections.get(conn)  # see if conn label exist
            if lbl is None:  # build if it does not.
                lbl = arcade.Text(
                    text="0", x=mx, y=my,
                    anchor_x="center", anchor_y="center",
                    font_name=font, font_size=self.scale // 10,
                    color=color.ORANGE,
                    batch=self.text_batch_c)
                self.text_connections[conn] = lbl
            lbl.text = f"{len(conn.current_occupants)}"
            lbl.x, lbl.y = mx, my
        if not self.zooming:  # only draw text whilst we are NOT zooming
            self.text_batch_c.draw()
        for hub in hubs:  # finally draw hubs.
            oc = self.colors_outlines.get(hub.zone_type, color.BLUE)
            hx = hub.pos[0] * self.spread * self.scale + cx
            hy = hub.pos[1] * self.spread * self.scale + cy
            self.hub_coords[hub] = (hx, hy, r_out)
            arcade.draw_circle_outline(hx, hy, r_out, oc,
                                       border_width=r_out * 0.2,
                                       num_segments=6)
            if hub.color != Color.RAINBOW:
                ic = self.convert_color(hub.color)
                arcade.draw_circle_filled(hx, hy, r_fill, ic,
                                          num_segments=6)
            else:
                pts: list[tuple[float, float]] = []
                cols: list[AColor] = []
                for i in range(6):
                    ax, ay = _HEX6[i]
                    bx, by = _HEX6[(i + 1) % 6]
                    pts += [(hx, hy),
                            (hx + ax * r_fill, hy + ay * r_fill),
                            (hx + bx * r_fill, hy + by * r_fill)]
                    cols += [color.WHITE, _RAINBOW[i],
                             _RAINBOW[(i + 1) % 6]]
                arcade.shape_list.create_triangles_filled_with_colors(
                    pts, cols).draw()
            nc = color.ORANGE if hub.color == Color.GRAY \
                else color.BATTLESHIP_GREY  # ensures we can always see txt.
            hlbl = self.text_hubs.get(hub)
            if hlbl is None:
                hlbl = arcade.Text(
                    text="0", x=hx, y=hy,
                    anchor_x="center", anchor_y="center",
                    font_name=font, font_size=self.scale // 5,
                    color=nc,
                    batch=self.text_batch_h)
                self.text_hubs[hub] = hlbl
            hlbl.text = f"{len(hub.current_occupants)}"
            hlbl.x, hlbl.y = hx, hy
            hlbl.color = nc
        if not self.zooming:
            self.text_batch_h.draw()

        self.sprite_list.draw()
