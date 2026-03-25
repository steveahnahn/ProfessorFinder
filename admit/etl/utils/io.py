"""I/O utilities for JSONL reading and writing."""

import json
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Union

import aiofiles


def write_jsonl(data: List[Dict[str, Any]], filepath: Union[str, Path]) -> None:
    """Write data to JSONL file synchronously."""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        for item in data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def read_jsonl(filepath: Union[str, Path]) -> List[Dict[str, Any]]:
    """Read JSONL file synchronously."""
    filepath = Path(filepath)
    if not filepath.exists():
        return []

    data = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    data.append(json.loads(line))
                except json.JSONDecodeError as e:
                    print(f"Warning: Failed to parse line in {filepath}: {e}")
                    continue

    return data


def stream_jsonl(filepath: Union[str, Path]) -> Generator[Dict[str, Any], None, None]:
    """Stream JSONL file line by line."""
    filepath = Path(filepath)
    if not filepath.exists():
        return

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as e:
                    print(f"Warning: Failed to parse line in {filepath}: {e}")
                    continue


async def write_jsonl_async(data: List[Dict[str, Any]], filepath: Union[str, Path]) -> None:
    """Write data to JSONL file asynchronously."""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
        for item in data:
            await f.write(json.dumps(item, ensure_ascii=False) + "\n")


async def read_jsonl_async(filepath: Union[str, Path]) -> List[Dict[str, Any]]:
    """Read JSONL file asynchronously."""
    filepath = Path(filepath)
    if not filepath.exists():
        return []

    data = []
    async with aiofiles.open(filepath, "r", encoding="utf-8") as f:
        async for line in f:
            line = line.strip()
            if line:
                try:
                    data.append(json.loads(line))
                except json.JSONDecodeError as e:
                    print(f"Warning: Failed to parse line in {filepath}: {e}")
                    continue

    return data


async def append_jsonl_async(item: Dict[str, Any], filepath: Union[str, Path]) -> None:
    """Append single item to JSONL file asynchronously."""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    async with aiofiles.open(filepath, "a", encoding="utf-8") as f:
        await f.write(json.dumps(item, ensure_ascii=False) + "\n")


def append_jsonl(item: Dict[str, Any], filepath: Union[str, Path]) -> None:
    """Append single item to JSONL file synchronously."""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, "a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def ensure_output_dirs(*paths: Union[str, Path]) -> None:
    """Ensure output directories exist."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def clean_filename(filename: str, max_length: int = 100) -> str:
    """Clean filename for safe filesystem usage."""
    # Replace unsafe characters
    unsafe_chars = '<>:"/\\|?*'
    for char in unsafe_chars:
        filename = filename.replace(char, "_")

    # Replace spaces and multiple underscores
    filename = filename.replace(" ", "_")
    while "__" in filename:
        filename = filename.replace("__", "_")

    # Limit length
    if len(filename) > max_length:
        name_part = filename[: max_length - 10]  # Leave room for extension
        extension = filename[max_length - 10 :]
        if "." in extension:
            extension = "." + extension.split(".")[-1]
        else:
            extension = ""
        filename = name_part + extension

    return filename.strip("_")


def get_unique_filepath(base_path: Union[str, Path], extension: str = "") -> Path:
    """Generate unique filepath by adding counter if file exists."""
    base_path = Path(base_path)
    if extension and not extension.startswith("."):
        extension = f".{extension}"

    # If extension provided, replace the current extension
    if extension:
        base_path = base_path.with_suffix(extension)

    if not base_path.exists():
        return base_path

    # File exists, add counter
    counter = 1
    stem = base_path.stem
    suffix = base_path.suffix
    parent = base_path.parent

    while True:
        new_path = parent / f"{stem}_{counter}{suffix}"
        if not new_path.exists():
            return new_path
        counter += 1


def count_jsonl_lines(filepath: Union[str, Path]) -> int:
    """Count number of lines in JSONL file."""
    filepath = Path(filepath)
    if not filepath.exists():
        return 0

    count = 0
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                count += 1

    return count


def filter_jsonl(
    input_filepath: Union[str, Path],
    output_filepath: Union[str, Path],
    filter_func: callable,
) -> int:
    """Filter JSONL file based on filter function. Returns number of items kept."""
    input_filepath = Path(input_filepath)
    output_filepath = Path(output_filepath)
    output_filepath.parent.mkdir(parents=True, exist_ok=True)

    kept_count = 0
    with (
        open(input_filepath, "r", encoding="utf-8") as infile,
        open(output_filepath, "w", encoding="utf-8") as outfile,
    ):
        for line in infile:
            line = line.strip()
            if not line:
                continue

            try:
                item = json.loads(line)
                if filter_func(item):
                    outfile.write(json.dumps(item, ensure_ascii=False) + "\n")
                    kept_count += 1
            except json.JSONDecodeError as e:
                print(f"Warning: Failed to parse line: {e}")
                continue

    return kept_count
