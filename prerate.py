import pickle
from copy import deepcopy

from loader101 import Loader101
from trueskill_system import System

DATA_DIR = "history"


def rate_url(system, loader, url):
    while True:
        try:
            print(url)
            try:
                l1, l2 = loader.get_list(url)
            except FileNotFoundError:
                break
            system.rate(l1, l2)
            system.save()
            print(sorted(system.players.items(), key=lambda x: -x[1].mu))
            break
        except KeyError as e:
            system.add_player(str(e)[1:-1])
            system.save()


def main():
    system = System(DATA_DIR)
    loader = Loader101(DATA_DIR)
    with open("pks.txt", encoding="utf-8") as fo:
        games = fo.readlines()
        games.reverse()

    try:
        with open(f"{DATA_DIR}/historical.pkl", "rb") as handle:
            historical = pickle.load(handle)
    except FileNotFoundError:
        historical = {}

    try:
        with open(f"{DATA_DIR}/lasturl.pkl", "rb") as handle:
            last_url = pickle.load(handle)
    except FileNotFoundError:
        last_url = 0

    last_date = None
    for line in games:
        url = line.split(" ")[0]
        if int(url[-6:]) <= last_url:
            continue
        date = line.split(" ")[1]
        if last_date != date:
            historical[last_date] = deepcopy(system.players)
            last_date = date
            with open(f"{DATA_DIR}/historical.pkl", "wb") as handle:
                pickle.dump(historical, handle)
            with open(f"{DATA_DIR}/lasturl.pkl", "wb") as handle:
                pickle.dump(int(url[-6:]), handle)
        rate_url(system, loader, url)

    historical[last_date] = deepcopy(system.players)
    with open(f"{DATA_DIR}/historical.pkl", "wb") as handle:
        pickle.dump(historical, handle)


if __name__ == "__main__":
    main()
