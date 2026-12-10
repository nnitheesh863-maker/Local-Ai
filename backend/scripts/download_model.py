from pathlib import Path
from huggingface_hub import snapshot_download


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = "Qwen/Qwen2.5-0.5B-Instruct"
SAVE_FOLDER = PROJECT_ROOT / "downloaded_model"


def main() -> None:
    print(f"Downloading {MODEL_NAME} into {SAVE_FOLDER}...")
    snapshot_download(repo_id=MODEL_NAME, local_dir=str(SAVE_FOLDER))
    print(f"Done. Model saved in: {SAVE_FOLDER}")


if __name__ == "__main__":
    main()
