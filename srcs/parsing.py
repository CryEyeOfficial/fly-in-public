from pydantic import BaseModel, Field, ValidationError, field_validator
from enum import Enum
from .error_handler import ErrorHandler, ErrorType
from typing import Any
from .colors import Color
from rich.progress import Progress
from argparse import Namespace


class OptionalMetadata(str, Enum):
    """Holds the keys of possible metadata arguments
    for hubs. Inherits from `str` and `Enum`.
    """
    ZONE = "zone"
    COLOR = "color"
    MAX_DRONES = "max_drones"


class ZoneType(str, Enum):
    """Holds the possible ZoneType values.

    Inherits from `str` and `Enum`.
    """
    NORMAL = "normal"
    BLOCKED = "blocked"
    RESTRICTED = "restricted"
    PRIORITY = "priority"

# deprecated
# class Color(str, Enum):
#     GRAY = "gray"
#     RED = "red"
#     GREEN = "green"
#     BLUE = "blue"
#     # from here we will extract all colors !


class HubConfig(BaseModel):
    """Pydantic Model validator to validate,
    Parsed Hubs.

    Inherits from `BaseModel`

    Raises:
        ValueError: In case of bad parsed input.

    Returns:
        HubConfig: The validated HubConfig model.
    """
    name: str
    x_coord: int = Field()
    y_coord: int = Field()
    max_drones: int = Field(default=1, ge=1)
    zone: ZoneType = Field(default=ZoneType.NORMAL)
    color: Color = Field(default=Color.GRAY)

    @field_validator("name")
    def validate_name(cls, v: str) -> str:
        """Validates the Hubs name.
        Raises are wrapped in ValidationError by pydantic.

        Args:
            v (str): The hubs name.

        Raises:
            ValueError: Raise in case name contains '-' or spaces.
            ValueError: Raise in case name is empty.

        Returns:
            str: The validated name string.
        """
        if "-" in v or " " in v:
            raise ValueError("Name may not contain '-' or spaces !")
        if len(v) == 0:
            raise ValueError("Name may not be empty !")
        return v

    def model_post_init(self, context: Any) -> None:
        """Override of model_post_init().

        Its only purpose here is to default to gray if
        an unknown color was set in the config.

        Args:
            context (Any): Unused, inherited by override.
        """
        try:
            Color(self.color)
        except ValueError:
            self.color = Color.GRAY


class Connection(BaseModel):
    """Connection Pydantic model, validates and ensures a correct input.

    Inherits from `BaseModel`

    Raises:
        ValidationError: Pydantic validation error if a value is incorrect.
    """
    src: str
    dest: str
    max_link_capacity: int = Field(default=1, ge=1)

    def model_post_init(self, context: Any) -> None:
        """Override of model_post_init().

        Its only purpose here is to ensure the passed `src`
        and `dest` are not the same.

        Args:
            context (Any): Unused, inherited by override.

        Raises:
            ValueError: Wrapped in ValidationError,
            in case connection and destination
            are the same.
        """
        if self.src == self.dest:
            raise ValueError("Connection destination and"
                             " source cannot be the same !")


class Config(BaseModel):
    """Pydantic Model to validate our config.

    Most importantly validates the number of drones,
    start and end hubs being defined.

    Raises:
        ValidationError: If a value input does
                         not correspond to
                         its field restrictions.

    """
    nb_drones: int = Field(ge=1, le=200)
    start: HubConfig
    end: HubConfig
    hubs: list[HubConfig]
    connections: list[Connection]


class Parsing():
    """Parsing Class Holding all stage methods of the parsing."""
    def __init__(self, config: Namespace) -> None:
        """`Parsing` Class constructor, just holds
        argsparse config.

        Args:
            config (Namespace): The argsparse config.
        """
        self.config = config

    def parse_map(self, filepath: str) -> Config:
        """Wrapper method that calls all stages of the parsing.

        Args:
            filepath (str): The path to the map file.

        Returns:
            Config: The Validated Pydantic Model of our parsed map.
        """
        file = self.read_file(filepath)
        kvp_dict = self.parsing_stage_kvp(file)
        return self.serialization_stage(kvp_dict)

    def read_file(self, filepath: str) -> str:
        """`Stage 1` of the parsing.

        Reads the file with context manager and handles any file errors.

        Args:
            filepath (str): The path to the map file.

        Returns:
            str: The raw content of the file.
        """
        error_handler = ErrorHandler("File Retrieval")
        p = Progress()
        p.start()
        t = p.add_task("Reading File...                     ", total=1)
        content = ""
        try:
            with open(filepath, "r", encoding="utf-8") as file:
                content = file.read()
            p.advance(t, 1)
        except Exception as e:
            error_handler.add_error(ErrorType.PARSING,
                                    f"Error occured whilst fetching file: {e}")
        if content == "":
            error_handler.add_error(
                ErrorType.PARSING,
                "Error occured whilst fetching file: Empty File")
        p.stop()
        error_handler.handle_errors(print_warn=self.config.print_warnings,
                                    warning_is_error=self.config.warn_is_error)
        return content

    def parsing_stage_kvp(self, file_content: str) -> dict[str, list[str]]:
        """`Stage 2` of the parsing.

        Here we split the raw file content into lines.

        And parse them into a key value pair `dict`.

        Error cases checked here:

        - Empty File
        - Not all required entries present.
        - Non ascii characters in the file (corruption or devious student).
        - Double entries.
        - First uncommented line not being `nb_drones` kvp.
        - No connections in map.

        Args:
            file_content (str): The raw text content of the map file.

        Returns:
            r (dict[str, list[str]]): A dictionary containing key
                                      value pairs of the entries
                                      for serialization.
        """
        error_handler = ErrorHandler("Parsing")
        kvp_dict = dict()
        lines = file_content.split("\n")
        required = ["nb_drones", "start_hub", "end_hub"]
        valid_keys = ["nb_drones", "start_hub", "end_hub", "connection", "hub"]
        p = Progress()
        required_keys_found = []
        if len(lines) <= 1:
            error_handler.add_error(ErrorType.PARSING,
                                    ("File empty or single entry !"))
        p.start()
        t = p.add_task("Parsing File...                     ",
                       total=len(lines))
        for idx, line in enumerate(lines, 0):
            try:
                if line.startswith("#") or len(line) == 0:
                    p.advance(t, 1)
                    continue
                if "#" in line:
                    line = line.split("#", 1)[0]
                    line = line.rstrip()
                if not line.isascii():
                    error_handler.add_error(ErrorType.PARSING,
                                            f"Line {idx} contains non "
                                            f"ascii characters ! Line: {line}")
                    p.advance(t, 1)
                    continue
                if line.startswith(" ") or line.endswith(" "):
                    error_handler.add_error(ErrorType.PARSING,
                                            f"Line {idx} has trailing "
                                            f"or leading whitespace !"
                                            f" Line: '{line}'")
                kvp_ent = line.split(": ", 1)
                if len(kvp_ent) != 2:
                    error_handler.add_error(ErrorType.KVP, (idx, line))
                else:
                    k, v = kvp_ent
                    if k not in valid_keys:
                        error_handler.add_error(ErrorType.VALIDATION,
                                                (k,
                                                 f"Invalid key at line {idx}"
                                                 f", valid keys are "
                                                 f"{valid_keys}."
                                                 f" Line: '{line}'"))
                    if k in required and k in required_keys_found:
                        error_handler.add_error(ErrorType.PARSING,
                                                f"Double entry detected "
                                                f"for '{k}'!")
                    elif k in required:
                        required_keys_found.append(k)
                    if k not in kvp_dict:
                        kvp_dict.update({k: [v]})
                    else:
                        kvp_dict[k].append(v)
            except Exception as e:
                error_handler.add_error(ErrorType.STD_ERR,
                                        f"Error occured during parsing: {e}")
            p.advance(t, 1)
        if len(required_keys_found) != 3:
            missing = [i for i in required if i not in required_keys_found]
            error_handler.add_error(ErrorType.PARSING,
                                    f"Not all required keys "
                                    f"provided, missing "
                                    f"{missing}")
        elif (len(required_keys_found) > 0
              and required_keys_found[0] != "nb_drones"):
            error_handler.add_error(ErrorType.PARSING,
                                    "First uncommented line "
                                    "must be 'nb_drones' !")
        if not kvp_dict.get("connection"):
            error_handler.add_error(ErrorType.PARSING,
                                    "Config must atleast contain one "
                                    "connection !")
        p.stop()
        error_handler.handle_errors(print_warn=self.config.print_warnings,
                                    warning_is_error=self.config.warn_is_error)
        return kvp_dict

    def _serialize_hub(self, value: str,
                       error_handler: ErrorHandler) -> HubConfig:
        """Serialization stage helper, handles multiple error cases
        and raises Value/Validation errors if an error is encountered.

        These errors are caught by the serialization stage when raised.

        Args:
            value (str): The raw text representing the hub.
            error_handler (ErrorHandler): The serialization stages
                                          error handler to be able,
                                          to add warnings easily.

        Warns:
            - Negative Coordinates.
            - Unknown Color -> Defaults to Gray.

        Raises:
            ValueError | ValidationError :

            - Double metadata definition.
            - Invalid metadata format.
            - Unknown metadata arg.
            - Various validation error cases on pydantic model validation.

        Returns:
            HubConfig: The validated HubConfig (Pydantic `BaseModel`).
        """
        value_lst: list[str] = value.split(maxsplit=3)
        valid_meta_args = ["color", "max_drones", "zone"]
        if len(value_lst) in (3, 4):
            hub_data = {"name": value_lst[0],
                        "x_coord": value_lst[1],
                        "y_coord": value_lst[2]}
        if len(value_lst) == 4:
            if value_lst[3].startswith("[") and value_lst[3].endswith("]"):
                meta_raw = value_lst[3].strip("[]")
                meta_args = meta_raw.split()
                for arg in meta_args:
                    arg_split = arg.split("=", 1)
                    if len(arg_split) != 2:
                        raise ValueError
                    if (arg_split[0] not in valid_meta_args):
                        raise ValueError(f"Invalid metadata arg: {arg}, "
                                         f"Valid = {valid_meta_args}")
                    else:
                        key, val = arg_split[0], arg_split[1]
                        if key not in hub_data.keys():
                            hub_data.update({key: val})
                        else:
                            raise ValueError(f"Double metadata arg definition:"
                                             f" {key} was already defined, "
                                             f"Arg: {arg}")
            else:
                raise ValueError("Invalid Metadata format:"
                                 " must start and end with"
                                 " square brackets (['args'])!")
        elif len(value_lst) not in (3, 4):
            raise ValueError(f"Bad format: {value_lst}")
        color_f = hub_data.get("color", "gray")
        name = hub_data.get("name", "Unknown")
        try:
            x, y = int(hub_data['x_coord']), int(hub_data['y_coord'])
        except Exception:
            None  # \/ handle non int in pydantic model... \/
        else:
            if x < 0:
                error_handler.add_error(ErrorType.WARNING,
                                        f"Negative X coord for {name}")
            if y < 0:
                error_handler.add_error(ErrorType.WARNING,
                                        f"Negative Y coord for {name}")
        try:
            Color(color_f)
        except ValueError:
            error_handler.add_error(ErrorType.WARNING,
                                    f"Color: {color_f}"
                                    f" unknown, defaulting to Gray "
                                    f"for hub {name}")
        return HubConfig.model_validate(hub_data)  # here :)

    def _serialize_connection(self, value: str,
                              error_handler: ErrorHandler) -> Connection:
        """Serializes the raw connection config read from the map.

        Args:
            value (str): Raw connection config text.
            error_handler (ErrorHandler): Serialization stage error handler
                                          to easily add warns.

        Raises:
            ValueError | ValidationError:
                - On invalid connection format.
                - On double metadata arg.
                - On unknown metadata arg.
                - On invalid metadata format.
                - ValidationError on bad args passed
                  to `Connetion` pydantic model.


        Returns:
            Connection: Validated `Connection` pydantic model.
        """
        valid_meta_args = ["max_link_capacity"]
        parts = value.split(maxsplit=1)
        link = parts[0].split("-", 1)
        if len(link) != 2:
            raise ValueError(f"Invalid connection format, "
                             f"expected 'src-dest': {value}")
        conn_data = {"src": link[0], "dest": link[1]}
        if len(parts) == 2:
            meta = parts[1]
            if meta.startswith("[") and meta.endswith("]"):
                for arg in meta.strip("[]").split():
                    arg_split = arg.split("=", 1)
                    if len(arg_split) != 2:
                        raise ValueError(f"Invalid metadata: {arg}")
                    if arg_split[0] not in valid_meta_args:
                        raise ValueError(f"Invalid metadata arg: {arg}, "
                                         f"Valid = {valid_meta_args}")
                    key, val = arg_split[0], arg_split[1]
                    if key in conn_data:
                        raise ValueError(f"Double metadata arg definition: "
                                         f"{key} was already defined")
                    conn_data[key] = val
            else:
                raise ValueError("Invalid metadata format:"
                                 " must start and end with"
                                 " square brackets (['args'])!")
        return Connection.model_validate(conn_data)

    def serialization_stage(self, kvp_dict: dict[str, list[str]]) -> Config:
        """`Stage 3` of the parsing. Serializes the kvp dictionary
        received from
        parsing Stage 2.

        Multiple Pydantic aswell as other validation steps are executed,

        to ensure correctness of input.

        Args:
            kvp_dict (dict[str, list[str]]): The dictionary passed from
                                             `parsing_stage_kvp()`

        Returns:
            Config: The validated pydantic model config holding
                    all of our hubs and connections
                    aswell as other parts of the config.
        """
        error_handler = ErrorHandler("Serialization")
        nb_drones = int(kvp_dict.get("nb_drones", "-1")[0])
        hubs_list = kvp_dict.get("hub", [])
        conn_list = kvp_dict.get("connection", [])
        total = 2 + len(hubs_list) + len(conn_list) + 1
        p = Progress()
        p.start()
        t = p.add_task("Serializing...                      ", total=total)
        hubs: list[HubConfig] = []
        start = None
        end = None
        config: Config | None = None
        try:
            start = self._serialize_hub(kvp_dict.get("start_hub", "mypy")[0],
                                        error_handler)
        except ValidationError as e:
            err_details = e.errors(include_context=False, include_url=False)
            error_handler.add_error(ErrorType.VALIDATION,
                                    ("start_hub",
                                     f"Bad definition (start): "
                                     f"{err_details}"))
        except Exception as e:
            error_handler.add_error(ErrorType.VALIDATION,
                                    ("start_hub",
                                     f"Bad definition (start): "
                                     f"{e}"))
        p.advance(t, 1)
        try:
            end = self._serialize_hub(kvp_dict.get("end_hub", [""])[0],
                                      error_handler)
        except ValidationError as e:
            err_details = e.errors(include_context=False, include_url=False)
            error_handler.add_error(ErrorType.VALIDATION,
                                    ("end_hub",
                                     f"Bad definition (end): "
                                     f"{err_details}"))
        except Exception as e:
            error_handler.add_error(ErrorType.VALIDATION,
                                    ("end_hub",
                                     f"Bad definition (end): "
                                     f"{e}"))
        p.advance(t, 1)
        all_hubs: list[HubConfig] = hubs.copy()
        if start and end:
            all_hubs.extend([start, end])
        for hub in hubs_list:
            try:
                hub_new = self._serialize_hub(hub, error_handler)
                overlaps = [h.name for h in all_hubs
                            if h.x_coord == hub_new.x_coord
                            and h.y_coord == hub_new.y_coord]
                if hub_new.name in [h.name
                                    for h
                                    in all_hubs]:
                    error_handler.add_error(ErrorType.VALIDATION,
                                            (f"hub: {hub}",
                                             "Double entry detected !"))
                    continue
                elif len(overlaps) > 0:
                    error_handler.add_error(ErrorType.WARNING,
                                            (f"hub: {hub}"
                                             f" Hub Overlaps with one "
                                             f"or more nodes! -> {overlaps}"))
                all_hubs.append(hub_new)
                hubs.append(hub_new)
            except ValidationError as e:
                err_details = e.errors(
                    include_context=False, include_url=False)
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"hub: {hub}",
                                         f"Bad hub definition: "
                                         f"{err_details}"))
            except Exception as e:
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"hub: {hub}",
                                         f"Bad hub definition: {e}"))
            p.advance(t, 1)
        hub_names = [hub.name for hub in all_hubs]
        connections = []
        for connection in conn_list:
            try:
                conn = self._serialize_connection(connection, error_handler)
            except ValidationError as e:
                err_details = e.errors(
                    include_context=False, include_url=False)
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"connection: {connection}",
                                         f"Bad connection definition: "
                                         f"{err_details}"))
                p.advance(t, 1)
                continue
            except Exception as e:
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"connection: {connection}",
                                         f"Bad connection definition: {e}"))
                p.advance(t, 1)
                continue
            if conn.src not in hub_names:
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"connection: {connection}",
                                         f"Source for connection "
                                         f"not defined ({conn.src})"))
            if conn.dest not in hub_names:
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"connection: {connection}",
                                         f"Destination for connection "
                                         f"not defined ({conn.dest})"))
            conn_inv = Connection(src=conn.dest, dest=conn.src,
                                  max_link_capacity=conn.max_link_capacity)
            if conn in connections or conn_inv in connections:
                error_handler.add_error(ErrorType.VALIDATION,
                                        (f"connection: {connection}",
                                         "Double connection entry detected !"))
            else:
                connections.append(conn)
            p.advance(t, 1)
        if start is not None and end is not None:
            try:
                config = Config(nb_drones=nb_drones, start=start,
                                end=end, hubs=hubs, connections=connections)
            except Exception as e:
                error_handler.add_error(ErrorType.STD_ERR,
                                        f"Pydantic Validation Error at "
                                        f"Config instantiation: {e}")
        else:
            error_handler.add_error(ErrorType.STD_ERR,
                                    "Missing start or end hub definition")
        p.advance(t, 1)
        p.stop()
        error_handler.handle_errors(print_warn=self.config.print_warnings,
                                    warning_is_error=self.config.warn_is_error)
        assert config is not None
        return config
