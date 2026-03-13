from .mapping import DroneMap, Drone, DroneHub, DroneState
from .parsing import ZoneType
from .error_handler import ErrorType, ErrorHandler
from rich.progress import Progress
from argparse import Namespace
import heapq
import sys


class Algorithm():
    """Algorithm Class Holding all important methods for solving the maze."""
    def __init__(self, dmap: DroneMap, arg_config: Namespace,
                 silent: bool = False) -> None:
        """Class constructor for the Algorithm class.

        Combined complexity: O((V + E) log V) + O(N^3 * E^2)

        Worst Case !

        Args:
            dmap (DroneMap): DroneMap instance containing the map with drones
                             already positioned at the start hub.
            arg_config (Namespace): arguments fetched with argsparse.
            silent (bool, optional): Optionally toggle off rich progress bar.
                                     Defaults to False.
        """
        sys.setrecursionlimit(10000)  # just to be sure
        self.arg_config = arg_config
        self.dmap = dmap
        self.start = self.dmap.get_start()
        self.end = self.dmap.get_end()
        self.end.dist_from_end = 0
        self.max_depth_reached = 0
        try:  # max 10 rec depth
            self.depth_rec_cap = max(0, min(int(arg_config.rec_depth), 10))
        except Exception:
            self.depth_rec_cap = 0
        self.silent = silent
        self.score_dijkstra()
        self.rescore_paths()

    def score_dijkstra(self) -> None:
        """Initial Reverse-Dijkstra scoring of the map.

        Time complexity: O((V + E) log V)
        - V being the number of hubs on the map.
        - E being the number of connections on the map.

        Once run all hubs will have a score indicating
        their distance from the end.
        """
        handler = ErrorHandler("Dijkstra Scoring")
        unvisited: list[tuple[float, str, DroneHub]] = [
            (hub.dist_from_end, hub.name, hub)
            for hub in self.dmap.hubs]
        visited: set[DroneHub] = set()
        heapq.heapify(unvisited)  # always sorted by dist
        with Progress() as p:
            if not self.silent:
                t = p.add_task("Setting Path scores with Dijkstra...",
                               total=len(self.dmap.hubs))
            while unvisited:
                dist, name, current = heapq.heappop(unvisited)
                if current in visited:
                    continue
                visited.add(current)
                if not self.silent:
                    p.update(t, advance=1)
                for connection in current.connections:
                    dest = connection.get_destination(current.name)
                    new_dist = current.dist_from_end + dest.get_cost()
                    if dest.dist_from_end > new_dist:
                        dest.dist_from_end = new_dist
                        # creates double entry because tuple
                        # is immutable, gets skipped later
                        # because it will become visited.
                        heapq.heappush(unvisited, (new_dist, dest.name, dest))
        if any(h.dist_from_end == float("inf") for h in self.dmap.hubs):  # V
            dead_nodes = [h for h in self.dmap.hubs
                          if h.dist_from_end == float('inf')]
            dead_node_names = [h.name for h in dead_nodes]
            et = ErrorType.WARNING
            extra_msg = "NONFATAL (end reachable) "
            if self.start in dead_nodes or self.end in dead_nodes:
                et = ErrorType.PARSING
                extra_msg = ("FATAL ! (start or end hub unconnected "
                             "or both unconnected) ")
            handler.add_error(et,
                              f"{extra_msg}-> Dead nodes on map "
                              f"(not connected to other nodes): "
                              f"{dead_node_names}")
        handler.handle_errors(
            print_warn=self.arg_config.print_warnings,
            warning_is_error=self.arg_config.warn_is_error
        )

    def rescore_paths(self) -> None:
        """Rescoring helper that runs after dijkstra scoring.

        Here we find the first fork and find equal paths end point
        (last hub before exit)

        Rescoring occurs as follows:
        - If a path has a different end point than other equal paths.
          We buff said path by reducing its cost (at first path node)
          By 0.10
        - If it has a different end point and is a priority,
          buff value is -0.2 to ensure priority stays prioritized.

        Number of buffs applied will always be nbr of reachable hubs
        connected to end node.
        """
        # buff forks that lead to exit without
        # hitting other paths
        start_point = self.start
        seen = set()
        hubs: list[DroneHub] = []
        # cost worst case: V
        while (len(start_point.connections) <= 1):  # find the first fork
            start_point = start_point.connections[0].get_destination(
                start_point.name)
            if start_point.is_end:
                return  # no fork case
        # cost worst case: E
        for c in start_point.connections:
            dest = c.get_destination(start_point.name)
            if dest and dest not in seen:
                seen.add(dest)  # skip hubs we already found
                # (in case multiple connections lead to it)
                hubs.append(dest)
        cheapest = min(h.dist_from_end for h in hubs)
        # get cheapest cost of hubs we collected.
        alternative_paths: list[DroneHub] = [
            h for h in hubs if h.dist_from_end == cheapest]
        # list of hubs with an equally cheap distance from end
        if len(alternative_paths) <= 1:
            return  # only 1 cheap path no rescoring needed
        start_end: dict[DroneHub, DroneHub] = {}
        # cost worst case: V + (E * V)
        for path in alternative_paths:  # V
            pos = path
            while (pos.dist_from_end != 0):
                conns = pos.connections
                best = min([c.get_destination(pos.name) for c in conns],
                           key=lambda x: x.dist_from_end)
                if best.is_end:
                    break
                pos = best
            start_end.update({path: pos})
        # cost worst case: V
        priority = [(k, v) for k, v in start_end.items()
                    if k.zone_type == ZoneType.PRIORITY]
        normal = [(k, v) for k, v in start_end.items()
                  if k.zone_type != ZoneType.PRIORITY]
        end_nodes = []
        for start, end in priority:
            if end not in end_nodes:
                end_nodes.append(end)
                start.dist_from_end -= 0.2
        for start, end in normal:
            if end not in end_nodes:
                end_nodes.append(end)
                start.dist_from_end -= 0.1
        # so total = V + E + (V + (E * V)) + V
        # 3V + E + ( E * V )
        # absorbed btw

    def _space_next_round(self, hub: DroneHub,
                          drone: Drone, depth: int) -> bool:
        """Helper function that checks with recursive look ahead
        if a hub will be occupied next round.

        Only gets called for restricted destinations.

        Complexity: ((E * N) + N)^10

        Beyond that the function will always return false.
        Args:
            hub (DroneHub): The target drone hub.
            drone (Drone): The drone wanting to move to target.
            depth (int): Recursive depth tracker.

        Returns:
            bool: True if the target is availabe, else false.
        """
        # N = NB of Drones
        incoming = 0
        max_exit = 0
        for conn in hub.connections:  # worst case E * N
            dest = conn.get_destination(hub.name)  # all conn leading to target
            for d in conn.current_occupants:  # worst case N
                if d == drone:
                    continue
                if conn.get_destination(d.current_hub.name) == hub:
                    incoming += 1
            # calculate best exit case (debuff for possible exits)
            if (dest.dist_from_end < hub.dist_from_end
                    and dest.zone_type != ZoneType.BLOCKED):
                if dest.zone_type == ZoneType.RESTRICTED:
                    max_exit += max(0, (conn.max_drones
                                        - len(conn.current_occupants)))
                else:
                    max_exit += max(0, (min(dest.max_drones, conn.max_drones)
                                        - len(dest.current_occupants)))
        outbound = 0
        if depth <= self.depth_rec_cap:  # actually sorting drones makes
            # this nearly irrelevant.
            for d in hub.current_occupants:  # N
                if outbound == max_exit:
                    break
                if d == drone:
                    continue
                if self.get_next_move(d, depth) is not None:
                    # ^N if recursion. 0-0
                    outbound += 1  # ingenious move btw
        outbound = min(outbound, max_exit)
        capacity = (incoming - outbound
                    + len(hub.current_occupants))
        return bool(capacity < hub.max_drones)  # (-1) for our drone
        # globally ((E * N) + N)^R R being longest chain of restricted zones.
        # capped: ((E * N) + N)^10

    def get_next_move(self, drone: Drone, depth: int = 0) -> DroneHub | None:
        """Returns the best target DroneHub if move is possible.

        Complexity: O(E * ((E * N) + N)) worst case (restricted...)

        Comlexity with Recursion: O(E * ((E * N) + N)^10)

        Args:
            drone (Drone): Drone to calculate move for.
            depth (int, optional): Recursion depth tracker. Defaults to 0.

        Returns:
            d (DroneHub | None): DroneHub object if move is possible, else
                                 None if no possible
                                 target or drone was tranziting to restricted.
        """
        self.max_depth_reached = max(self.max_depth_reached, depth)
        current = drone.current_hub
        best = None
        best_dist = float("inf")
        for connection in current.connections:  # E
            dest = connection.get_destination(current.name)
            if dest.dist_from_end > current.dist_from_end:
                continue
            if not connection.is_available():
                continue
            if dest == self.end:
                return dest
            if dest.zone_type == ZoneType.RESTRICTED:
                if not self._space_next_round(dest, drone, depth + 1):
                    continue
            elif not dest.is_available():
                continue
            if (dest.dist_from_end < best_dist or
                (dest.zone_type == ZoneType.PRIORITY
                 and dest.dist_from_end <= best_dist)):
                best_dist = dest.dist_from_end
                best = dest
            elif best and dest.dist_from_end == best_dist:
                # pick less congested
                if (len(dest.current_occupants) / dest.max_drones
                   < len(best.current_occupants) / best.max_drones):
                    best = dest
                    best_dist = dest.dist_from_end
        return best

    def _real_dist(self, drone: Drone) -> float:
        """Real distance helper, so we can treat
        tranziting drones as being already arrived
        at their dest.

        Args:
            drone (Drone): Drone object to get destination.

        Returns:
            float: The dijkstra calculated distance from end.
        """
        if (drone.current_connection and drone.status
           == DroneState.WAITING_IN_TRANSIT):  # get real dist for
            # transit and waiting drones
            return float(drone.current_connection.get_destination(
                drone.current_hub.name).dist_from_end)
        return float(drone.current_hub.dist_from_end)

    def do_sim(self) -> list[list[str]]:
        """Runs the pathfinding simulation, using dijkstra scores

        and recursive look ahead for restricted.

        Returns:
            list[list[str]]: A 2d array of strings representing individual
                             drone moves in a turn.
        """
        import time
        turns = 0
        output = []
        start = time.monotonic()
        p = Progress()
        p.start()
        t = p.add_task("Solving Map...                      ",
                       total=len(self.dmap.drones))
        while any(not drone.finished for drone in self.dmap.drones):  # N
            round = []
            sorted_drones = sorted(self.dmap.drones,
                                   key=lambda x: self._real_dist(x))  # Nlog(N)
            # sort by distance, so we keep the natural order
            # that happened at assignment
            # eg d0 waits for a round -> move back in list, no mor fifo
            for drone in sorted_drones:  # N
                try:
                    drone.am_i_cheating(turns)
                except Exception as e:
                    print(f"\033[31m[CHEATING] \033[33m{e}\033[0m")
                    sys.exit(1)
                if drone.current_hub == self.end:
                    drone.finished = True
                if drone.finished:
                    p.advance(t, 1)
                    continue
                if drone.status == DroneState.WAITING_IN_TRANSIT:
                    result = drone.transit(turns, "")
                    if result:
                        round.append((drone, result))
                    continue
                next_hub = self.get_next_move(drone)  # E * ((E * N) + N)^10
                if next_hub is None:
                    continue
                result = drone.transit(turns, next_hub.name)
                if result:
                    round.append((drone, result))
            for drone in sorted_drones:  # N
                if drone.status == DroneState.TRANSITING:
                    res = drone.finish_transit()
                    round.append((drone, res))
            sorted_moves = sorted(round, key=lambda x: self._real_dist(x[0]))
            # again n log n o-0
            sorted_moves_txt = [m[1] for m in sorted_moves]
            output.append(sorted_moves_txt)
            turns += 1
        # N = nB drones, E = nb conns, R longest chain of restricted
        # total complexity of pathfinding worst case:
        # N^2 * (E * ((E * N) + N)^min(10, R, N)) + 2*(n*log(n))
        # we will add a recursion flag -rec
        # with no rec : N^2 * (E * ((E * N) + N)) + 2*(n*log(n))
        # with dijktra and simplified -> O((V + E) log V) + O(N^3 * E^2)
        p.stop()
        print(f"\033[32mDone ! Completed Map in "
              f"\033[0m{turns - 1}\033[32m turns\033[0m")
        print(f"{float(time.monotonic() - start):.5f}s "
              "\033[36msolve time.")
        print(f"Max recursion depth reached:\033[0m {self.max_depth_reached}")
        return output[:-1]
