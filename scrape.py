import pickle

from tqdm import tqdm

from loader101 import Loader101

DATA_DIR = "scrape"


def scrape_records(file_name):
    loader = Loader101(DATA_DIR)
    try:
        with open(f"{DATA_DIR}/lists.pkl", "rb") as handle:
            scraped = pickle.load(handle)
    except FileNotFoundError:
        scraped = {}

    with open(file_name, encoding="utf-8") as fo:
        games = fo.readlines()
        games.reverse()

    for line in tqdm(games):
        url, _ = line.split(" ")
        print(url)
        if url in scraped:
            continue
        try:
            record_list = loader.get_list(url)
        except FileNotFoundError:
            continue
        scraped[url] = record_list
        with open(f"{DATA_DIR}/lists.pkl", "wb") as handle:
            pickle.dump(scraped, handle)


if __name__ == "__main__":
    scrape_records("mayo.txt")
