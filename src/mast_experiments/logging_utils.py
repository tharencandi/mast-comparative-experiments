import logging
from pathlib import Path


def setup_logging(script_dir: Path, *, logger_name: str = "mast.experiment", log_filename: str = "experiment.log") -> logging.Logger:
    """Configure logging to console and file.

    Keeps the same behavior as the original monolithic script, but makes it
    reusable across experiments.
    """
    project_dir = Path(script_dir).parent
    log_dir = project_dir / "out" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / log_filename

    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger
