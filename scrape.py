from loader101 import Loader101
import pickle
from tqdm import tqdm

DATA_DIR = "scrape"
loader = Loader101(DATA_DIR)

try:
    scraped = pickle.load(open(f"{DATA_DIR}/lists.pkl", "rb"))
except FileNotFoundError:
    scraped = {}


def scrape_records(file_name):
    with open(file_name, "r") as fo:
        games = fo.readlines()
        games.reverse()

    for line in tqdm(games):
        url, date = line.split(' ')
        print(url)
        if url in scraped.keys():
            continue
        try:
            record_list = loader.get_list(url)
        except FileNotFoundError:
            continue
        scraped[url] = record_list
        pickle.dump(scraped, open(f"{DATA_DIR}/lists.pkl", "wb"))


if __name__ == "__main__":
    scrape_records("mayo.txt")
