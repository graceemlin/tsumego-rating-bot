from trueskill import TrueSkill
import os
import pickle
import copy

# env = TrueSkill(mu=1500, sigma=400, beta=200, draw_probability=0.1)

# r1 = env.Rating()
# r2 = env.Rating()
# r3 = env.Rating()
# rated_groups = env.rate([(r1,), (r2,), (r3,)], ranks=[0,1,2])


class System:
    def __init__(self, data_dir=None):
        self.env = TrueSkill(mu=1500, sigma=300, beta=200, tau=7, draw_probability=0.1)
        self.data_dir = data_dir
        if data_dir is None:
            self.players = {}
            self.history = [{}]
            self.nickname_map = {}
        else:
            try:
                self.players = pickle.load(open(f"{data_dir}/players.pkl", "rb"))
            except FileNotFoundError:
                self.players = {}
            try:
                self.history = pickle.load(open(f"{data_dir}/history.pkl", "rb"))
            except FileNotFoundError:
                self.history = [{}]
            try:
                self.nickname_map = pickle.load(open(f"{data_dir}/nickname_map.pkl", "rb"))
            except FileNotFoundError:
                self.nickname_map = {}


    def _save_history(self):
        self.history.append(copy.deepcopy(self.players))
        if len(self.history) > 10:
            self.history = self.history[1:]

    def save(self):
        if self.data_dir is None:
            return
        if not os.path.exists(self.data_dir):
            os.mkdir(self.data_dir)
        pickle.dump(self.players, open(f"{self.data_dir}/players.pkl", "wb"))
        pickle.dump(self.history, open(f"{self.data_dir}/history.pkl", "wb"))
        pickle.dump(self.nickname_map, open(f"{self.data_dir}/nickname_map.pkl", "wb"))

    def add_player(self, name, r0=1500):
        if name in self.players.keys():
            raise KeyError("{name} already exists")
        self.players[name] = self.env.Rating(mu=r0)
        self.nickname_map[name] = name
        self._save_history()

    def rate(self, names, ranks=None):
        names = [self.nickname_map[name] for name in names]
        if ranks is None:
            ranks = [i for i in range(len(names))]
        new_ratings = self.env.rate(
            [(self.players[name],) for name in names],
            ranks=ranks
        )
        for i in range(len(new_ratings)):
        	self.players[names[i]] = new_ratings[i][0]
        self._save_history()

    def get_rating(self, name):
        return round(self.players[self.nickname_map[name]].mu)

    def undo(self, num_commands=1):
        if len(self.history) < num_commands + 1:
            raise ValueError("No history")
        # print('not undoed')
        # print(self.players)
        # print(self.history)
        self.players = copy.deepcopy(self.history[len(self.history) - num_commands - 1])
        self.history = self.history[:len(self.history) - num_commands]
        # print('undoed')
        # print(self.players)
        # print(self.history)

    def add_nickname(self, nick, name):
        self.nickname_map[nick] = name
        self._save_history()

