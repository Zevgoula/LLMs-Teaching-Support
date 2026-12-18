# slides_process_runner.py
import sys
from pathlib import Path

from extract_from_pptx_pdf import combine, extract
from local_vlm import run as describe_slides
from quiz import generate_and_save_quiz
from slide_transc_merge import merge_slides_and_transcript  

def main(lecture_dir: Path):
    extract(lecture_dir / "slides.pdf", lecture_dir)   # 1
    describe_slides(lecture_dir)                       # 2
    combine(lecture_dir)                               # 3
    merge_slides_and_transcript()                        # 4
    generate_and_save_quiz(lecture_dir)                  # 5

if __name__ == "__main__":
    main(Path(sys.argv[1]))