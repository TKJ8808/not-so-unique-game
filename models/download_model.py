import os
import sys
import urllib.request

def download_model(url: str, output_path: str) -> None:
    """
    Download a model file with a progress bar.
    """
    print(f"Downloading from {url}")
    print(f"Saving to {output_path}")
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    def report_progress(block_num: int, block_size: int, total_size: int) -> None:
        if total_size > 0:
            downloaded = block_num * block_size
            percent = downloaded * 100 / total_size
            percent = min(100.0, percent)
            sys.stdout.write(f"\rDownload Progress: {percent:.2f}% ({downloaded / (1024 * 1024):.2f} MB / {total_size / (1024 * 1024):.2f} MB)")
            sys.stdout.flush()
        else:
            downloaded = block_num * block_size
            sys.stdout.write(f"\rDownloaded: {downloaded / (1024 * 1024):.2f} MB")
            sys.stdout.flush()

    try:
        urllib.request.urlretrieve(url, output_path, reporthook=report_progress)
        print("\nDownload completed successfully.")
    except Exception as e:
        print(f"\nError downloading model: {e}")
        sys.exit(1)

if __name__ == "__main__":
    MODEL_URL = "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf"
    OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Qwen2.5-3B-Instruct-Q4_K_M.gguf")
    
    download_model(MODEL_URL, OUTPUT_FILE)
