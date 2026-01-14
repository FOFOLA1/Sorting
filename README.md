# Sorting Algorithms Benchmark

A Python benchmark suite for comparing the performance and memory usage of various sorting algorithms on different datasets.

## Algorithms
- Bubble Sort
- Selection Sort
- Merge Sort
- Quick Sort (3-way partition)
- Insertion Sort
- Heap Sort
- Radix Sort (Integers and strings)

## Features
- **Concurrent Execution**: Runs algorithms in separate processes.
- **Resource Monitoring**: Tracks execution time and memory usage.
- **Progress Tracking**: Real-time progress updates in the console.
- **Safety**: Includes timeout mechanisms to stop long-running sorts; saves partial results on timeout.
- **Output**: Saves sorted results to `sorted_outputs/`.

## Usage
1. Place input text files in `input_data/`.
2. Install dependencies:
   * Create a virtual environment (optional, but recommended):
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows use `venv\Scripts\activate`
    ```
   * Run:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the benchmark:
   ```bash
   python main.py
   ```

## Configuration
Adjust settings at the top of `main.py`:
- `TIMEOUT_HOURS`: Maximum execution time before stopping.
- `FILES_TO_TEST`: List of filenames from `input_data/` to benchmark.
- `OUTPUT_DIR`: Directory to save sorted outputs.
- `INPUT_DIR`: Directory containing input files.

## Adding New Algorithms
1. Create a new function in `main.py` that will have two parameters:
    - List[Any]: list to sort
    - on_progress=None: callback for progress updates
2. Add the function to the `ALGORITHMS` list.

## Requirements
- Python 3.7+
- `psutil` library for resource monitoring.