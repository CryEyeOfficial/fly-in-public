from .parsing import Parsing
from .mapping import DroneMap
from .algo import Algorithm
import argparse
from .error_handler import ErrorHandler, ErrorType as ET
import os
import warnings
import logging
import pyglet
warnings.filterwarnings("ignore")
logging.getLogger("arcade").setLevel(logging.ERROR)
logging.getLogger("pyglet").setLevel(logging.ERROR)
os.environ.setdefault("ALSOFT_DRIVERS", "pulse")
pyglet.options['audio'] = ('openal', 'silent')


def parse_args() -> argparse.Namespace:
    """Argsparse helper that parses program arguments from,
    `argv` for those of you familiar with `C`.

    Returns:
        argparse.Namespace: The config based on parsed arguments.
    """
    arg_parser = argparse.ArgumentParser()
    arg_parser.description = (
        "\033[32mFly-In Project with universal output visualizer.\033[0m")
    arg_parser.add_argument("map_path",
                            help="Path to the map file")
    arg_parser.add_argument(
        "-Werror", "--warn_is_error",
        help="Treat all warnings as Errors ! (and thus exit on warn)",
        action="store_true"
    )
    arg_parser.add_argument(
        "-pwarn", "--print_warnings",
        help="Print warning cases that occured",
        action="store_true"
    )
    arg_parser.add_argument(
        "-sound", "--activate_sound",
        help=("Activate Sound (unstable on WSL2), "
              "good audio drivers recommended"),
        action="store_true"
    )
    arg_parser.add_argument("-s", "--solution_file",
                            metavar="path_to_solution_file",
                            help=("Give path to a solution file"
                                  "for visualization replay"))
    arg_parser.add_argument("-op", "--output_name",
                            metavar="output_path",
                            help=("path and name of the solution "
                                  "file generated to save"))
    arg_parser.add_argument("-r", "--rec_depth",
                            metavar="(int) max recursion depth",
                            help=("path and name of the solution "
                                  "file generated to save"))
    args = arg_parser.parse_args()
    if not args.output_name:
        args.output_name = "output.txt"
    return args


def run_sim() -> None:
    """Pseudo 'Main' that executes our entire pipeline."""
    handler = ErrorHandler("Global Handler")
    arg_config = parse_args()
    path = arg_config.map_path
    parser = Parsing(arg_config)
    config = parser.parse_map(path)
    d_map = DroneMap(config, arg_config)
    algo = Algorithm(d_map, arg_config)
    arg_config.print_warnings = False  # dont double print warns
    d_map_viz = DroneMap(config, arg_config)
    algo_viz = Algorithm(d_map_viz, arg_config, True)
    turns = algo.do_sim()
    algo_move_count = len(turns)
    try:
        with (open(arg_config.output_name, "w", encoding="utf-8")
              as save_file):
            for turn in turns:
                save_file.write(" ".join([action for action in turn]) + "\n")
    except Exception as e:
        handler.add_error(ET.PARSING, f"Error occured during "
                          f"output file save ! -> {e}")
    try:
        if arg_config.solution_file:
            print(f"Loading Solution from: "
                  f"\033[33m{arg_config.solution_file}\033[0m")
            turns = []
            with (open(arg_config.solution_file, "r", encoding="utf-8")
                  as solution):
                s = solution.read().rstrip("\n")
                lines = s.split("\n")
                for line in lines:
                    turn = line.split(" ")
                    turns.append(turn)
    except Exception as e:
        handler.add_error(ET.PARSING, f"Error occured whilst reading replay "
                                      f"file! -> {e}")
    else:
        print("\033[32mSolution File Loaded !\033[0m")

    handler.handle_errors(print_warn=arg_config.print_warnings,
                          warning_is_error=arg_config.warn_is_error)
    from .user_interface import visualize  # late import so the audio works
    try:
        visualize(d_map_viz, turns, algo_viz, algo_move_count,
                  sound=arg_config.activate_sound)
    except Exception as e:
        print(f"\033[31m[Error]\033[0m Occured "
              f"during Visualizer runtime -> {e}")
        exit(1)


if __name__ == "__main__":
    run_sim()
