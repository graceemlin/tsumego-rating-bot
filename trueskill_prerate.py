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
with open("pksmarchupdated", "r") as fo:
	games = fo.readlines()
	# games.reverse()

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
	# day = (datetime.strptime(date, "%Y-%m-%d\n") - start_date).days
	# best = [result_list[0]]
	# loss = []
	# for res in result_list[1:]:
	# 	if (res[1] > best[0][1]) or (res[1] == best[0][1] and res[2] < best[0][2]):
	# 		loss += best
	# 		best = [res]
	# 	elif res[1] == best[0][1] and res[2] == best[0][2]:
	# 		best.append(res)
	# 	else:
	# 		loss.append(res)

	# assert len(best) + len(loss) == len(result_list)
	# # print(result_list)
	# # print(best)
	# # print(loss)
	# for winner in best:
	# 	for loser in loss:
	# 		whr.create_game(winner[0], loser[0], "B", day, 0)

# whr.iterate(250)
# print(whr.get_ordered_ratings(current=True))
# # print(whr.ratings_for_player('wh1rled'))
# whr.save_base("whr.pkl")