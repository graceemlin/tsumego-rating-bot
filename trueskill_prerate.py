from trueskill_system import System
import pickle
from datetime import datetime
import time

s = System('ts')
start_date = datetime.strptime("2022-09-08", "%Y-%m-%d")

alias = {
    'mastertt15': 'tzbk',
    'lvewis': 'vlewis',
    'saladin5': 'pandafox',
    'terrible': 'terrific',
    'Terrified': 'terrific',
    'chuulian': '唐杰1996'
}

def convert_to_ranks(recordList):
    # slightly cursed way to get ordering
    sorted_records = sorted(recordList, key=lambda a: int(a[1]) * -100 + int(a[2]))
    ranks = []
    rank = 0
    last_score = -10000
    for i in range(len(sorted_records)):
        score = int(sorted_records[i][1]) * -100 + int(sorted_records[i][2])
        if score > last_score:
            rank += 1
            last_score = score
        ranks.append(rank)

    return list(map(lambda x: x[0], sorted_records)), ranks

results = pickle.load(open("scrape/lists.pkl", "rb"))

def rate_file(file_name):
    with open(file_name, "r") as fo:
        games = fo.readlines()
        games.reverse()

    for line in games:
        url, date = line.split(' ')
        print(url)
        print(sorted(list(s.players.items()), key=lambda x: -x[1].mu))
        try:
            result_list = results[url]
            if isinstance(result_list, tuple):
                names, ranks = result_list
                names = [alias[x] if x in alias.keys() else x for x in names]
            else:
                result_list = [[alias[x[0]] if x[0] in alias.keys() else x[0], int(x[1]), int(x[2])] for x in result_list]
                names, ranks = convert_to_ranks(result_list)
        except KeyError:
            continue
        while True:
            try:
                s.rate(names, ranks)
                s.save()
                break
            except KeyError as e:
                # z = input(f"Enter username for {e}: ")
                # loader.add_username(str(e)[1:-1], str(e)[1:-1])
                s.add_player(str(e)[1:-1])
                # s.add_nickname(str(e)[1:-1], str(e)[1:-1])
                s.save()

if __name__ == "__main__":
    rate_file("mayo.txt")
