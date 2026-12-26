import pickle
from datetime import datetime

from trueskill_system import System

start_date = datetime.strptime("2022-09-08", "%Y-%m-%d")

alias = {
    "mastertt15": "tzbk",
    "lvewis": "vlewis",
    "saladin5": "pandafox",
    "terrible": "terrific",
    "Terrified": "terrific",
    "chuulian": "唐杰1996",
}


def convert_to_ranks(recordList):
    def score_of(item):
        return int(item[1]) * -100 + int(item[2])

    sorted_records = sorted(recordList, key=score_of)
    ranks = []
    rank = 0
    last_score = -10000
    for record in sorted_records:
        score = score_of(record)
        if score > last_score:
            rank += 1
            last_score = score
        ranks.append(rank)

    return [record[0] for record in sorted_records], ranks


def rate_file(file_name):
    s = System("ts")
    with open("scrape/lists.pkl", "rb") as handle:
        results = pickle.load(handle)

    with open(file_name, encoding="utf-8") as fo:
        games = fo.readlines()
        games.reverse()

    for line in games:
        url, _ = line.split(" ")
        print(url)
        print(sorted(s.players.items(), key=lambda x: -x[1].mu))
        try:
            result_list = results[url]
            if isinstance(result_list, tuple):
                names, ranks = result_list
                names = [alias.get(x, x) for x in names]
            else:
                result_list = [
                    [alias.get(x[0], x[0]), int(x[1]), int(x[2])]
                    for x in result_list
                ]
                names, ranks = convert_to_ranks(result_list)
        except KeyError:
            continue
        while True:
            try:
                s.rate(names, ranks)
                s.save()
                break
            except KeyError as e:
                s.add_player(str(e)[1:-1])
                s.save()


if __name__ == "__main__":
    rate_file("mayo.txt")
