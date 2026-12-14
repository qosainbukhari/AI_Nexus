import csv
import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import requests
from ddgs import DDGS
from PIL import Image, ImageOps

ROOT = Path("YCC_Webinar_Images")
IMAGES_PER_TOPIC = 3
TOPICS = {
    "01_Technology_Introduction": [
        "student developing video game real photo",
        "student coding website real photo",
        "person using AI chatbot laptop",
        "online computer science tutoring real photo",
        "manual expense tracking receipts",
    ],
    "02_Python": [
        "Python Jupyter pandas data analysis screenshot",
        "Python pygame game screenshot",
        "Python Streamlit expense tracker screenshot",
        "Python tkinter quiz application screenshot",
        "Python file organizer project screenshot",
        "Python grade calculator GUI screenshot",
    ],
    "03_Web_Development": [
        "HTML CSS JavaScript same webpage comparison",
        "responsive restaurant website screenshot",
        "React ecommerce shopping cart screenshot",
        "student learning dashboard Moodle screenshot",
        "developer portfolio website screenshot",
        "frontend backend database architecture diagram",
    ],
    "04_App_Development": [
        "Google Maps navigation app screenshot",
        "Uber booking app screenshot",
        "Duolingo learning app screenshot",
        "Flutter habit tracker screenshot",
        "student assignment planner mobile app screenshot",
        "Flutter expense manager screenshot",
        "Flutter weather app screenshot",
    ],
    "05_Machine_Learning": [
        "Netflix recommendation interface screenshot",
        "Gmail spam detection screenshot",
        "machine learning classification regression clustering diagram",
        "machine learning training prediction pipeline diagram",
        "Streamlit house price prediction screenshot",
        "SMS spam classifier Streamlit screenshot",
        "movie recommender Streamlit screenshot",
        "retail sales forecasting dashboard",
    ],
    "06_Deep_Learning": [
        "deep learning medical X ray heatmap research",
        "speech recognition transcription screenshot",
        "TensorFlow Playground neural network screenshot",
        "MNIST handwritten digit neural network diagram",
        "CNN feature extraction visualization",
        "MNIST digit recognizer drawing app screenshot",
        "Gradio cat dog classifier screenshot",
        "sentiment analysis dashboard",
        "plant disease detection CNN app screenshot",
    ],
    "07_Computer_Vision": [
        "YOLO traffic vehicle detection bounding boxes",
        "industrial machine vision defect inspection",
        "football player detection tracking",
        "autonomous driving perception segmentation",
        "fruit detection counting bounding boxes",
        "computer vision supermarket checkout",
        "Ultralytics YOLO detection segmentation pose comparison",
        "MediaPipe hand landmarks",
        "OpenCV hand gesture volume control screenshot",
        "YOLO vehicle counting project",
        "recyclable waste object detection",
        "MediaPipe squat counter pose estimation",
    ],
    "08_Generative_AI": [
        "ChatGPT educational explanation screenshot",
        "Adobe Firefly generation interface screenshot",
        "GitHub Copilot VS Code screenshot",
        "ElevenLabs text to speech interface",
        "NotebookLM study guide screenshot",
        "Claude artifacts application screenshot",
        "LLM next token prediction diagram",
        "RAG document retrieval architecture diagram",
        "AI study assistant quiz flashcards screenshot",
        "RAG PDF chatbot citations Streamlit screenshot",
        "AI customer support chatbot screenshot",
        "AI quiz generator application screenshot",
    ],
    "09_Prompt_Engineering": [
        "ChatGPT structured prompt screenshot",
        "Claude document analysis screenshot",
        "Gemini multimodal image analysis screenshot",
        "Perplexity research citations screenshot",
        "Gamma presentation editor screenshot",
        "Canva Magic Studio screenshot",
        "weak vs structured prompt comparison",
        "NotebookLM flashcards quiz screenshot",
        "Notion content calendar screenshot",
    ],
    "10_AI_Agents_Automation": [
        "n8n AI agent workflow editor screenshot",
        "Zapier multi step workflow editor screenshot",
        "Make scenario automation editor screenshot",
        "AI agent tools memory architecture diagram",
        "n8n human approval workflow",
        "n8n daily business report workflow",
        "n8n Google Calendar Gmail assistant workflow",
        "n8n customer support email classification workflow",
        "n8n research agent workflow",
        "Zapier email categorization workflow",
        "n8n student study reminder workflow",
    ],
    "11_Integrated_Project": [
        "AI student learning dashboard study planner quiz chatbot screenshot"
    ],
}


def fetch(item):
    url = item.get("image", "")
    if not url.startswith(("https://", "http://")):
        return None
    try:
        with requests.get(
            url, timeout=(6, 12), stream=True, headers={"User-Agent": "Mozilla/5.0"}
        ) as r:
            r.raise_for_status()
            data = bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data) > 15_000_000:
                    return None
        with Image.open(BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            if im.width < 500 or im.height < 300:
                return None
            im = im.convert("RGB")
            im.thumbnail((2200, 2200))
            out = BytesIO()
            im.save(out, "JPEG", quality=92)
        return out.getvalue(), item
    except Exception:
        return None


def main():
    ROOT.mkdir(exist_ok=True)
    seen = {hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob("*.jpg")}
    with (
        (ROOT / "sources.csv").open("a", newline="", encoding="utf-8-sig") as f,
        ThreadPoolExecutor(max_workers=6) as pool,
    ):
        writer = csv.writer(f)
        if f.tell() == 0:
            writer.writerow(
                ["file", "search_query", "title", "source_page", "image_url"]
            )
        for folder, queries in TOPICS.items():
            dest = ROOT / folder
            dest.mkdir(exist_ok=True)
            for i, query in enumerate(queries, 1):
                prefix = (
                    f"{i:02d}_" + "".join(c if c.isalnum() else "_" for c in query)[:65]
                )
                count = len(list(dest.glob(prefix + "__*.jpg")))
                if count >= IMAGES_PER_TOPIC:
                    continue
                try:
                    results = list(DDGS().images(query, max_results=12))
                except Exception as e:
                    print(f"Search failed: {query}: {e}")
                    time.sleep(3)
                    continue
                for result in pool.map(fetch, results):
                    if not result:
                        continue
                    data, item = result
                    digest = hashlib.sha256(data).hexdigest()
                    if digest in seen:
                        continue
                    seen.add(digest)
                    count += 1
                    path = dest / f"{prefix}__{count}.jpg"
                    path.write_bytes(data)
                    writer.writerow(
                        [
                            str(path),
                            query,
                            item.get("title", ""),
                            item.get("url", ""),
                            item.get("image", ""),
                        ]
                    )
                    f.flush()
                    if count >= IMAGES_PER_TOPIC:
                        break
                print(f"{count}/{IMAGES_PER_TOPIC}: {query}", flush=True)
                time.sleep(1.5)
    print(f"Finished: {ROOT.resolve()}")


if __name__ == "__main__":
    main()
