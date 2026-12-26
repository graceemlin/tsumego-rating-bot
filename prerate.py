from loader101 import Loader101
from trueskill_system import System
from copy import deepcopy
import pickle

DATA_DIR = 'history'
system = System(DATA_DIR)
loader = Loader101(DATA_DIR)

with open("pks.txt", "r") as fo:
    games = fo.readlines()
    games.reverse()

try:
    historical = pickle.load(open(f"{DATA_DIR}/historical.pkl", "rb"))
except FileNotFoundError:
    historical = {}

try:
    last_url = pickle.load(open(f"{DATA_DIR}/lasturl.pkl", "rb"))
except FileNotFoundError:
    last_url = 0
last_date = None
for line in games:
    url = line.split(' ')[0]
    if int(url[-6:]) <= last_url:
        continue
    date = line.split(' ')[1]
    if last_date != date:
        historical[last_date] = deepcopy(system.players)
        last_date = date
        pickle.dump(historical, open(f"{DATA_DIR}/historical.pkl", "wb"))
        pickle.dump(int(url[-6:]), open(f"{DATA_DIR}/lasturl.pkl", "wb"))

    while True:
        try:
            print(url)
            try:
                l1, l2 = loader.get_list(url)
            except FileNotFoundError:
                break
            system.rate(l1, l2)
            system.save()
            print(sorted(list(system.players.items()), key=lambda x: -x[1].mu))
            break
        except KeyError as e:
            # z = input(f"Enter username for {e}: ")
            loader.add_username(str(e)[1:-1], str(e)[1:-1])
            system.add_player(str(e)[1:-1])
            system.save()

historical[last_date] = deepcopy(system.players)
pickle.dump(historical, open("history/historical.pkl", "wb"))
