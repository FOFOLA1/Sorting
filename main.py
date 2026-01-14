import threading
import multiprocessing
import time
import os
import psutil
import sys
import random
import math
from typing import List, Callable, Any, Dict


# --- Configuration ---
TIMEOUT_HOURS = 0.003
TIMEOUT_SECONDS = TIMEOUT_HOURS * 3600
REFRESH_RATE_SECONDS = 0.5
FILES_TO_TEST = [
    # "random_integers_10M.txt",
    # "random_words_10M.txt",
    # "random_10M_interval.txt",
    "random_words_1M.txt",
]
OUTPUT_DIR = "sorted_outputs"
INPUT_DIR = "input_data"


monitor_data: Dict[str, Any] = {}
stop_event = multiprocessing.Event()
completed_summaries: List[str] = []


def algorithm_runner(
    func: Callable,
    event: multiprocessing.Event,
    data: List[Any],
    filename: str,
    alg_name: str,
    queue: multiprocessing.Queue,
    input_size_bytes: int = 0,
    *args,
    **kwargs,
):
    global stop_event
    stop_event = event

    process = psutil.Process(os.getpid())

    initial_mem = process.memory_info().rss

    local_stats = {
        "algorithm": alg_name,
        "status": "running",
        "progress": 0.0,
        "start_time": time.time(),
        "end_time": None,
        "initial_mem_bytes": initial_mem,
        "input_size_bytes": 0,
        "peak_mem_allocated": 0,
        "avg_mem_allocated": 0,
        "mem_samples": [],
        "sorted": False,
        "last_sample_time": time.time(),
    }

    if input_size_bytes > 0:
        data_size_bytes = input_size_bytes
    else:
        data_size_bytes = sys.getsizeof(data)
        if isinstance(data, list):
            for i, item in enumerate(data):
                if i % 100000 == 0 and stop_event.is_set():
                    local_stats["status"] = "stopped during initialization"
                    local_stats["end_time"] = time.time()
                    queue.put(("done", alg_name, local_stats))
                    return
                data_size_bytes += sys.getsizeof(item)

    local_stats["input_size_bytes"] = data_size_bytes

    queue.put(("init", alg_name, local_stats))

    def reporter():
        local_stats["last_sample_time"] = time.time()

        while local_stats["status"] == "running":
            time.sleep(REFRESH_RATE_SECONDS)

            current_time = time.time()
            current_mem = process.memory_info().rss
            mem_diff = max(0, current_mem - initial_mem)

            local_stats["last_sample_time"] = current_time

            local_stats["mem_samples"].append(mem_diff)
            if mem_diff > local_stats["peak_mem_allocated"]:
                local_stats["peak_mem_allocated"] = mem_diff

            queue.put(
                (
                    "update",
                    alg_name,
                    {
                        "progress": local_stats["progress"],
                        "mem_samples": local_stats["mem_samples"][-1:],
                        "peak_mem_allocated": local_stats["peak_mem_allocated"],
                    },
                )
            )

    reporter_thread = threading.Thread(target=reporter, daemon=True)
    reporter_thread.start()

    def on_progress(p):
        local_stats["progress"] = p

    result = data
    try:
        result = func(data, on_progress=on_progress, *args, **kwargs)

        local_stats["status"] = "finished"
        local_stats["sorted"] = True
        local_stats["progress"] = 100.0
        output_suffix = "finished"

    except Exception as e:
        local_stats["status"] = f"stopped ({str(e)})"
        output_suffix = "exited"
    finally:
        local_stats["end_time"] = time.time()
        queue.put(("done", alg_name, local_stats))

        base_name = os.path.basename(filename)
        if not os.path.exists(OUTPUT_DIR):
            os.makedirs(OUTPUT_DIR)
        out_name = os.path.join(
            OUTPUT_DIR, f"{base_name}_{alg_name.replace(' ', '-')}_{output_suffix}.txt"
        )

        try:
            with open(out_name, "w") as f:
                for item in result:
                    f.write(f"{item}\n")
        except Exception as e:
            print(f"Error saving file {out_name}: {e}")


# --- Sorting Algorithms ---


def bubble_sort(arr: List[Any], on_progress=None):
    n = len(arr)

    for i in range(n):
        if stop_event.is_set():
            raise RuntimeError("Timeout")

        swapped = False
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swapped = True

        if on_progress:
            on_progress(((i + 1) / n) * 100)

        if not swapped:
            break
    return arr


def selection_sort(arr: List[Any], on_progress=None):
    n = len(arr)
    for i in range(n):
        if stop_event.is_set():
            raise RuntimeError("Timeout")

        min_idx = i
        for j in range(i + 1, n):
            if arr[j] < arr[min_idx]:
                min_idx = j

        arr[i], arr[min_idx] = arr[min_idx], arr[i]
        if on_progress:
            on_progress(((i + 1) / n) * 100)
    return arr


def merge(left, right):
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] < right[j]:
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


def merge_sort(arr: List[Any], on_progress=None):
    n = len(arr)
    if n <= 1:
        if on_progress:
            on_progress(100.0)
        return arr

    total_passes = math.ceil(math.log2(n))
    pass_count = 0

    width = 1
    while width < n:
        for i in range(0, n, 2 * width):
            if stop_event.is_set():
                raise RuntimeError("Timeout")

            left = i
            mid = min(i + width, n)
            right = min(i + 2 * width, n)

            if mid < n:
                merged = merge(arr[left:mid], arr[mid:right])
                arr[left:right] = merged

            if on_progress:
                current_pass_progress = (i + 2 * width) / n
                if current_pass_progress > 1.0:
                    current_pass_progress = 1.0

                total_progress = (
                    (pass_count + current_pass_progress) / total_passes
                ) * 100
                on_progress(min(100.0, total_progress))

        width *= 2
        pass_count += 1

    if on_progress:
        on_progress(100.0)
    return arr


def partition_3way(arr, low, high):
    rand_pivot_idx = random.randint(low, high)
    arr[low], arr[rand_pivot_idx] = arr[rand_pivot_idx], arr[low]

    pivot = arr[low]

    lt = low
    gt = high
    i = low + 1

    while i <= gt:
        if arr[i] < pivot:
            arr[lt], arr[i] = arr[i], arr[lt]
            lt += 1
            i += 1
        elif arr[i] > pivot:
            arr[gt], arr[i] = arr[i], arr[gt]
            gt -= 1
        else:
            i += 1
    return lt, gt


def quick_sort(arr: List[Any], on_progress=None):
    n = len(arr)
    if n <= 1:
        if on_progress:
            on_progress(100.0)
        return arr

    stack = [(0, n - 1)]

    sorted_elements_count = 0
    total_elements = n

    while stack:
        if "stop_event" in globals() and stop_event.is_set():
            raise RuntimeError("Timeout")

        low, high = stack.pop()

        if low >= high:
            continue

        lt, gt = partition_3way(arr, low, high)
        sorted_elements_count += gt - lt + 1

        if on_progress:
            on_progress(min(100.0, (sorted_elements_count / total_elements) * 100))

        if lt - 1 > low:
            stack.append((low, lt - 1))
        else:
            if lt - 1 == low:
                sorted_elements_count += 1

        if gt + 1 < high:
            stack.append((gt + 1, high))
        else:
            if gt + 1 == high:
                sorted_elements_count += 1

    if on_progress:
        on_progress(100.0)

    return arr


def insertion_sort(arr: List[Any], on_progress=None):
    n = len(arr)
    for i in range(1, n):
        if stop_event.is_set():
            raise RuntimeError("Timeout")

        key = arr[i]
        j = i - 1
        while j >= 0 and arr[j] > key:
            arr[j + 1] = arr[j]
            j -= 1
        arr[j + 1] = key

        if on_progress:
            on_progress(((i + 1) / n) * 100)
    return arr


def heapify(arr, n, i):
    largest = i
    left = 2 * i + 1
    right = 2 * i + 2

    if left < n and arr[left] > arr[largest]:
        largest = left

    if right < n and arr[right] > arr[largest]:
        largest = right

    if largest != i:
        arr[i], arr[largest] = arr[largest], arr[i]
        heapify(arr, n, largest)


def heap_sort(arr: List[Any], on_progress=None):
    n = len(arr)

    for i in range(n // 2 - 1, -1, -1):
        heapify(arr, n, i)

    for i in range(n - 1, 0, -1):
        if stop_event.is_set():
            raise RuntimeError("Timeout")

        arr[i], arr[0] = arr[0], arr[i]
        heapify(arr, i, 0)

        if on_progress:
            on_progress(((n - i) / n) * 100)
    return arr


def counting_sort_for_radix(arr, exp):
    n = len(arr)
    output = [0] * n
    count = [0] * 10

    for i in range(n):
        index = (arr[i] // exp) % 10
        count[index] += 1

    for i in range(1, 10):
        count[i] += count[i - 1]

    for i in range(n - 1, -1, -1):
        index = (arr[i] // exp) % 10
        output[count[index] - 1] = arr[i]
        count[index] -= 1

    for i in range(n):
        arr[i] = output[i]


def counting_sort_for_radix_string(arr, index):
    n = len(arr)
    output = [0] * n
    count = [0] * 256

    for i in range(n):
        char_code = 0
        if index < len(arr[i]):
            char_code = ord(arr[i][index])

        if char_code >= 256:
            char_code = 255
        count[char_code] += 1

    for i in range(1, 256):
        count[i] += count[i - 1]

    for i in range(n - 1, -1, -1):
        char_code = 0
        if index < len(arr[i]):
            char_code = ord(arr[i][index])
        if char_code >= 256:
            char_code = 255

        output[count[char_code] - 1] = arr[i]
        count[char_code] -= 1

    for i in range(n):
        arr[i] = output[i]


def radix_sort(arr: List[Any], on_progress=None):
    if not arr:
        return arr

    is_string = isinstance(arr[0], str)

    if is_string:
        max_len = max(len(s) for s in arr)
        for i in range(max_len - 1, -1, -1):
            if stop_event.is_set():
                raise RuntimeError("Timeout")

            counting_sort_for_radix_string(arr, i)

            if on_progress:
                on_progress(((max_len - i) / max_len) * 100)
    else:
        min_val = min(arr)
        shift = 0
        if min_val < 0:
            shift = min_val
            for i in range(len(arr)):
                if i % 100000 == 0 and stop_event.is_set():
                    raise RuntimeError("Timeout")
                arr[i] -= shift

        max1 = max(arr)
        if max1 == 0:
            num_digits = 1
        else:
            num_digits = math.floor(math.log10(abs(max1))) + 1

        exp = 1
        for i in range(num_digits):
            if stop_event.is_set():
                raise RuntimeError("Timeout")

            counting_sort_for_radix(arr, exp)
            exp *= 10

            if on_progress:
                on_progress(((i + 1) / num_digits) * 100)

        if shift != 0:
            for i in range(len(arr)):
                if i % 100000 == 0 and stop_event.is_set():
                    raise RuntimeError("Timeout")
                arr[i] += shift
    return arr


ALGORITHMS = [
    selection_sort,
    bubble_sort,
    insertion_sort,
    heap_sort,
    merge_sort,
    quick_sort,
    radix_sort,
]


def load_data(filename):
    data = []
    if not os.path.exists(INPUT_DIR):
        print(f"Input directory {INPUT_DIR} does not exist.")
        return []
    filepath = os.path.join(INPUT_DIR, filename)
    try:
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data.append(int(line))
                except ValueError:
                    data.append(line)
    except FileNotFoundError:
        print(f"File {filepath} not found.")
        return []
    return data


def print_progress(start_time):
    output = []
    if sys.stdout.isatty():
        output.append("\033[H\033[J")

    if completed_summaries:
        output.extend(completed_summaries)
        output.append("\n" + "=" * 30 + "\n")

    elapsed = time.time() - start_time
    output.append(
        f"--- Sorting Progress (Elapsed: {elapsed:.2f}s / Limit: {TIMEOUT_SECONDS}s) ---"
    )

    process = psutil.Process(os.getpid())
    total_mem = process.memory_info().rss / (1024 * 1024)
    output.append(f"Total Process Memory: {total_mem:.2f} MB")
    output.append("-" * 120)

    for _, stats in monitor_data.items():
        prog = stats["progress"]
        status = stats["status"]
        algo = stats["algorithm"]

        current_alloc = 0
        if stats["mem_samples"]:
            current_alloc = stats["mem_samples"][-1] / (1024 * 1024)

        bar_len = 50
        filled = int(bar_len * prog / 100)
        bar = "█" * filled + "-" * (bar_len - filled)

        output.append(
            f"{algo:<15} | [{bar}] {prog:>5.1f}% | Mem Alloc: {current_alloc:>6.2f} MB | Status: {status}"
        )
    output.append("-" * 120)
    print("\n".join(output))


def calculate_deep_size(data):
    size = sys.getsizeof(data)
    if isinstance(data, list):
        size += sum(sys.getsizeof(item) for item in data)
    return size


def run_benchmark_for_file(filename):
    print(f"\n=== Starting Benchmark for {filename} ===")

    raw_data = load_data(filename)
    if not raw_data:
        print("No data loaded. Skipping.")
        return

    print("Calculating input size...")
    input_size_bytes = calculate_deep_size(raw_data)
    print(f"Input Size: {input_size_bytes / (1024*1024):.2f} MB")

    global monitor_data, stop_event
    monitor_data = {}
    stop_event.clear()

    processes = []
    queue = multiprocessing.Queue()

    for alg_func in ALGORITHMS:
        data_copy = list(raw_data)

        p = multiprocessing.Process(
            target=algorithm_runner,
            args=(
                alg_func,
                stop_event,
                data_copy,
                filename,
                alg_func.__name__,
                queue,
                input_size_bytes,
            ),
            name=f"Process-{alg_func.__name__}",
        )
        processes.append(p)
        p.start()

    start_time = time.time()

    active_processes = len(processes)

    while active_processes > 0:
        current_time = time.time()

        if current_time - start_time > TIMEOUT_SECONDS:
            stop_event.set()
            if current_time - start_time > TIMEOUT_SECONDS + 5:
                for p in processes:
                    if p.is_alive():
                        p.terminate()

        while not queue.empty():
            try:
                msg = queue.get_nowait()
                msg_type = msg[0]
                alg_name = msg[1]

                if msg_type == "init":
                    monitor_data[alg_name] = msg[2]
                elif msg_type == "update":
                    if alg_name in monitor_data:
                        data = msg[2]
                        monitor_data[alg_name]["progress"] = data["progress"]
                        monitor_data[alg_name]["mem_samples"].extend(
                            data["mem_samples"]
                        )
                        monitor_data[alg_name]["peak_mem_allocated"] = data[
                            "peak_mem_allocated"
                        ]
                elif msg_type == "done":
                    monitor_data[alg_name] = msg[2]
                    active_processes -= 1
            except:
                break

        print_progress(start_time)
        time.sleep(REFRESH_RATE_SECONDS)

    for p in processes:
        p.join()
    print_summary(filename)


def print_summary(filename):
    summary_lines = []
    summary_lines.append(f"\n\n{'='*30}")
    summary_lines.append(f"SUMMARY FOR {filename}")
    summary_lines.append(f"{'='*30}")

    for _, stats in monitor_data.items():
        duration = (stats["end_time"] or time.time()) - stats["start_time"]

        avg_mem = 0
        if stats["mem_samples"]:
            avg_mem = sum(stats["mem_samples"]) / len(stats["mem_samples"])

        summary_lines.append(f"Algorithm: {stats['algorithm']}")
        summary_lines.append(f"  - Status: {stats['status']}")
        summary_lines.append(f"  - Duration: {duration:.2f} seconds")
        summary_lines.append(f"  - Sorted %: {stats['progress']:.2f}%")
        summary_lines.append(
            f"  - Input Size: {stats['input_size_bytes'] / (1024*1024):.2f} MB"
        )
        summary_lines.append(
            f"  - Memory Allocated (Peak): {stats['peak_mem_allocated'] / (1024*1024):.2f} MB"
        )
        summary_lines.append(
            f"  - Memory Allocated (Avg):  {avg_mem / (1024*1024):.2f} MB"
        )
        summary_lines.append("-" * 30)

    summary_text = "\n".join(summary_lines)
    print(summary_text)
    completed_summaries.append(summary_text)


if __name__ == "__main__":
    for fname in FILES_TO_TEST:
        run_benchmark_for_file(fname)
