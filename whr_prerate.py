from whr import whole_history_rating
import pickle
from datetime import datetime

whr = whole_history_rating.Base({'w2': 100})
start_date = datetime.strptime("2022-09-08", "%Y-%m-%d")

alias = {
    'mastertt15': 'tzbk',
    'lvewis': 'vlewis',
    'saladin5': 'pandafox',
    'terrible': 'terrific',
    'Terrified': 'terrific',
    'chuulian': '唐杰1996'
}

results = pickle.load(open("scrape/lists.pkl", "rb"))
with open("pksmarchupdated", "r") as fo:
    games = fo.readlines()

for line in games:
    url, date = line.split(' ')
    try:
        result_list = results[url]
        result_list = [[alias[x[0]] if x[0] in alias.keys() else x[0], int(x[1]), int(x[2])] for x in result_list]
    except KeyError:
        continue
    day = (datetime.strptime(date, "%Y-%m-%d\n") - start_date).days
    best = [result_list[0]]
    loss = []
    for res in result_list[1:]:
        if (res[1] > best[0][1]) or (res[1] == best[0][1] and res[2] < best[0][2]):
            loss += best
            best = [res]
        elif res[1] == best[0][1] and res[2] == best[0][2]:
            best.append(res)
        else:
            loss.append(res)

    assert len(best) + len(loss) == len(result_list)
    # print(result_list)
    # print(best)
    # print(loss)
    for winner in best:
        for loser in loss:
            whr.create_game(winner[0], loser[0], "B", day, 0)

whr.iterate(250)
print(whr.get_ordered_ratings(current=True))
# print(whr.ratings_for_player('wh1rled'))
whr.save_base("whr.pkl")
