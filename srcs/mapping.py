from .parsing import Config, Connection, ZoneType
from .error_handler import ErrorHandler, ErrorType
from argparse import Namespace
from enum import Enum
from .colors import Color


class DroneState(Enum):
    """DroneState Enum to keep track of drone movements."""
    IDLE = 0
    WAITING_IN_TRANSIT = 1
    TRANSITING = 2
    WON = 3


class DroneMap():
    """Holds the graphed Fly-In map with Hub, Connection and Drone instances.

    Essentially our playing board."""
    def __init__(self, config: Config, arg_config: Namespace):
        """Class constructor for `DroneMap`.

        Builds the graphed map.

        Args:
            config (Config): Parsed config holding all relevant map info.
            arg_config (Namespace): argsparse config.
        """
        self.config = config
        self.ac = arg_config
        self.error_handler = ErrorHandler("Hub Mapping")
        self.hubs: list[DroneHub] = []
        self.connections: list[DroneConnection] = []
        self.drones: list[Drone] = []
        self.turns = 0
        self._unpack_config()
        self._setup_connections()
        self._setup_drones()

    def get_start(self) -> 'DroneHub':
        """Helper that gets the designated start hub.

        Returns:
            DroneHub: Start hub DroneHub instance.
        """
        return next(hub for hub in self.hubs if hub.is_start is True)

    def get_end(self) -> 'DroneHub':
        """Helper that gets the designated end hub.

        Returns:
            DroneHub: End hub DroneHub instance.
        """
        return next(hub for hub in self.hubs if hub.is_end is True)

    def _unpack_config(self) -> None:
        """Unpacks and graphs map based on input given in __init__
        """
        for hub in self.config.hubs:
            new_hub = DroneHub(hub.name, (hub.x_coord, hub.y_coord),
                               hub.max_drones, ZoneType(hub.zone),
                               Color(hub.color))
            self.hubs.append(new_hub)
        start_hub = DroneHub(self.config.start.name,
                             (self.config.start.x_coord,
                              self.config.start.y_coord),
                             self.config.start.max_drones,
                             ZoneType(self.config.start.zone),
                             Color(self.config.start.color),
                             is_start=True)
        if start_hub.max_drones < self.config.nb_drones:
            self.error_handler.add_error(ErrorType.WARNING,
                                         f"Start hub cannot be "
                                         f"limited to less "
                                         f"drones than the global "
                                         f"number of drones ! -> "
                                         f"Global Drones:"
                                         f"{self.config.nb_drones} - "
                                         f"Start Hub Limitation: "
                                         f"{start_hub.max_drones}"
                                         f"\n          \033[32m"
                                         "Max Drones set "
                                         "to 10000"
                                         f" for start_hub\033[0m")
            start_hub.max_drones = 10000
        self.hubs.append(start_hub)
        end_hub = DroneHub(self.config.end.name,
                           (self.config.end.x_coord, self.config.end.y_coord),
                           self.config.end.max_drones,
                           ZoneType(self.config.end.zone),
                           Color(self.config.end.color),
                           is_end=True)
        if end_hub.max_drones < self.config.nb_drones:
            self.error_handler.add_error(ErrorType.WARNING,
                                         f"End hub cannot be "
                                         f"limited to less "
                                         f"drones than the global "
                                         f"number of drones ! -> "
                                         f"Global Drones:"
                                         f"{self.config.nb_drones} - "
                                         f"End Hub Limitation: "
                                         f"{end_hub.max_drones}"
                                         f"\n          \033[32m"
                                         "Max Drones set "
                                         "to 10000"
                                         f" for end_hub\033[0m")
            end_hub.max_drones = 10000
        if end_hub.zone_type == ZoneType.BLOCKED:
            self.error_handler.add_error(ErrorType.WARNING,
                                         "End Zone Type cannot "
                                         "be Blocked"
                                         "\n          \033[32m"
                                         "End Zone Type set "
                                         "to Normal"
                                         " for end_hub\033[0m")
            end_hub.zone_type = ZoneType.NORMAL
        self.hubs.append(end_hub)
        self.error_handler.handle_errors(
            print_warn=self.ac.print_warnings,
            warning_is_error=self.ac.warn_is_error)

    def _setup_connections(self) -> None:
        """Sets up connection instances, relaying them to
        their respective source and target hubs.
        """
        for id, connection in enumerate(self.config.connections):
            name = f"{connection.src}-{connection.dest}"
            self.connections.append(DroneConnection(self.hubs, connection,
                                                    id, name))
        for hub in self.hubs:
            for conn in self.connections:
                if (conn.src.name == hub.name
                   or conn.dest.name == hub.name):
                    hub.connections.append(conn)

    def _setup_drones(self) -> None:
        """Sets up drones, giving them a unique ID,
        aswell as moving them into the start hub.
        """
        start_hub = self.get_start()
        for id in range(1, self.config.nb_drones + 1):
            new_drone = Drone(id, start_hub)
            self.drones.append(new_drone)
            start_hub.current_occupants.append(new_drone)


class DroneHub():
    """DroneHub graph representation."""
    def __init__(self, name: str, pos: tuple[int, int], max_drones: int,
                 zone_type: ZoneType, color: Color, is_start: bool = False,
                 is_end: bool = False) -> None:
        """Class constructor for DroneHub, builds the graphed
        representation of a parsed hub.

        Args:
            name (str): The name of the Hub
            pos (tuple[int, int]): position of the hub as (x, y).
            max_drones (int): The max drone capacity of the Hub.
            zone_type (ZoneType): The ZoneType of the Hub (eg Restricted).
            color (Color): The color of the hub, important for GUI render.
            is_start (bool, optional): True if the hub is start.
                                       Defaults to False.
            is_end (bool, optional): True if the hub is end. Defaults to False.
        """
        self.name = name
        self.pos = pos
        self.max_drones = max_drones
        self.zone_type = zone_type
        self.color = color
        self.is_start = is_start
        self.is_end = is_end
        self.connections: list[DroneConnection] = []
        self.current_occupants: list[Drone] = []
        self.dist_from_end: float = float("inf")

    def is_available(self) -> bool:
        """Helper that returns zone availability based
        on ZoneType and current occupancy.

        Returns:
            bool: `True` if the zone is available else `False`.
        """
        if len(self.current_occupants) >= self.max_drones:
            return False
        if self.zone_type == ZoneType.BLOCKED:
            return False
        return True

    def get_cost(self) -> float:
        """Returns the cost to move into this Hub.
        Important for dijkstra scoring !

        Returns:
            float: 2 if the zone is Restricted,
                   Inf if it is blocked,
                   otherwise 1.
        """
        if self.zone_type == ZoneType.RESTRICTED:
            return 2
        elif self.zone_type == ZoneType.BLOCKED:
            return float("inf")
        return 1

    def enter_hub(self, drone: 'Drone') -> None:
        """Helper to move a drone into this Hub.

        Args:
            drone (Drone): The drone to enter into the hub.
        """
        self.current_occupants.append(drone)

    def leave_hub(self, drone: 'Drone') -> None:
        """Helper to make a drone leave a hub.

        Args:
            drone (Drone): The drone that wants to leave.
        """
        self.current_occupants.remove(drone)


class DroneConnection():
    """Drone connection graph representation."""
    def __init__(self, hubs: list[DroneHub],
                 connection_config: Connection, id: int, name: str) -> None:
        """Class Constructor for `DroneConnection` class.

        Args:
            hubs (list[DroneHub]): List of all hubs, used to map the hubs
                                   source and destination.
            connection_config (Connection): Config file returned from parsing.
            id (int): Unique ID assigned at initialization.
            name (str): The name of the Connection as parsed.
        """
        self.id = id
        self.name = name
        self.src = next(hub for hub in hubs
                        if hub.name == connection_config.src)
        self.dest = next(hub for hub in hubs
                         if hub.name == connection_config.dest)
        self.max_drones = connection_config.max_link_capacity
        self.current_occupants: list[Drone] = []

    def is_available(self) -> bool:
        """Helper that returns wether the Connection is
        accesible or not.

        Returns:
            bool: `True` if the connection can be entered, else `False`
        """
        if (len(self.current_occupants) >= self.max_drones
           or self.dest.zone_type == ZoneType.BLOCKED):
            return False
        return True

    def get_destination(self, src_name: str) -> DroneHub:
        """Helper that returns the destination hub,
        based on source.

        Args:
            src_name (str): The name of the source hub.

        Raises:
            ValueError: ValueError incase src_name is neiher
                        destination or source of the connection.
                        Used by GUI to detect cheating.
        Returns:
            DroneHub: The target DroneHub instance.
        """
        if src_name == self.src.name:
            return self.dest
        elif src_name == self.dest.name:
            return self.src
        raise ValueError(f"No endpoint matches '{src_name}' in connection "
                         f"{self.src.name}-{self.dest.name}")

    def enter_connection(self, drone: 'Drone') -> None:
        """Helper to enter a drone into the connection.

        Args:
            drone (Drone): The drone to enter into the connection.
        """
        self.current_occupants.append(drone)

    def leave_connection(self, drone: 'Drone') -> None:
        """Helper to make a drone leave the connection.

        Args:
            drone (Drone): The drone to remove from the connection.
        """
        self.current_occupants.remove(drone)


class Drone():
    """Drone object to move on the map graph."""
    def __init__(self, id: int, current_hub: DroneHub):
        """`Drone` Class constructor,
        this class is used to:

        - track drones on the map
        - check for cheating

        Args:
            id (int): Unique Drone ID
            current_hub (DroneHub): The current hub (start) of the drone.
        """
        self.id = id
        self.current_hub = current_hub
        self.status: DroneState = DroneState.IDLE
        self.current_connection: None | DroneConnection = None
        self.finished = False
        self.cooldown = 0
        self.visited_hubs: set[DroneHub] = set()

    def am_i_cheating(self, current_round: int) -> None:
        """Helper method that when called checks if this Drone
        is cheating.

        Args:
            current_round (int): The current turn.

        Raises:
            Exception: Drone Waited more than 1 turn in a connection
                       leading to a restriced zone.
            Exception: Drone entered a hub which had no capacity to hold it.
            Exception: Drone entered a connection which
                       had no capacity to hold it.
            Exception: Drone entered a blocked hub.
        """
        if (self.status == DroneState.WAITING_IN_TRANSIT and
           current_round - self.cooldown > 1):
            raise Exception(f"Cheating Drone {self.id} ! "
                            "Waited longer than 1 in Restricted")
        elif (len(self.current_hub.current_occupants)
              > self.current_hub.max_drones):
            raise Exception(f"Cheating Drone {self.id} ! "
                            f"Current Drone hub {self.current_hub.name}"
                            " has no capacity "
                            f"({len(self.current_hub.current_occupants)}"
                            f" / {self.current_hub.max_drones})"
                            "to accept drone")
        elif (self.current_connection and
              len(self.current_connection.current_occupants)
              > self.current_connection.max_drones):
            raise Exception(f"Cheating Drone {self.id} ! "
                            "Current Drone connection has no capacity "
                            "to accept drone")
        elif (self.current_hub.zone_type == ZoneType.BLOCKED):
            raise Exception(f"Cheating Drone {self.id} ! "
                            "Drone entered BLOCKED hub !")

    def transit(self, current_round: int, dest: str) -> str:
        """Executes a drones transit. If the drone is entering a restriced,
        it will wait till the next turn to enter it !

        Args:
            current_round (int): The current turn id.
            dest (str): The name of the destination Hub.

        Returns:
            str: The move the drone performed as a string.
        """
        if self.status != DroneState.WAITING_IN_TRANSIT:
            connection = [c for c in self.current_hub.connections
                          if c.get_destination(self.current_hub.name).name
                          == dest][0]
            destination = connection.get_destination(self.current_hub.name)
            self.current_hub.leave_hub(self)
            connection.enter_connection(self)
            self.current_connection = connection
            self.status = DroneState.TRANSITING
            if destination.zone_type == ZoneType.RESTRICTED:
                self.status = DroneState.WAITING_IN_TRANSIT
                self.cooldown = current_round + 1
                self.current_connection = connection
                return f"D{self.id}-{connection.name}"
            else:
                destination.enter_hub(self)  # enter so we get
                # actual dest occupancy count
        elif self.current_connection and self.cooldown <= current_round:
            conn = self.current_connection
            destination = conn.get_destination(self.current_hub.name)
            conn.leave_connection(self)
            self.current_connection = None
            self.status = DroneState.IDLE
            destination.enter_hub(self)
            self.current_hub = destination
            return f"D{self.id}-{destination.name}"
        return ""

    def finish_transit(self) -> str:
        """Helper to make transiting drones (to a non restricted)
        transit into their final destination at round end.

        This is done to be able to detect connection link cap
        cheating.

        Returns:
            str: The move the drone performed as a string.
        """
        if self.current_connection:
            self.current_connection.leave_connection(self)
            dest = self.current_connection.get_destination(
                self.current_hub.name)
        self.current_hub = dest
        self.status = DroneState.IDLE
        self.current_connection = None
        return f"D{self.id}-{dest.name}"
