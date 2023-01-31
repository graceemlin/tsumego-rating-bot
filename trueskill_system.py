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
        self.env = TrueSkill(mu=1500, sigma=300, beta=200, tau=3, draw_probability=0.1)
        self.data_dir = data_dir
        if data_dir is None:
            self.players = {}
            self.history = [{}]
            self.username_map = {}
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
                self.username_map = pickle.load(open(f"{data_dir}/username_map.pkl", "rb"))
            except FileNotFoundError:
                self.username_map = {}


    def _save_history(self):
        print(self.players)
        print(self.history)
        self.history.append(copy.deepcopy(self.players))
        if len(self.history) > 10:
            self.history = self.history[1:]
        print(self.players)
        print(self.history)

    def save(self):
        if self.data_dir is None:
            return
        if not os.path.exists(self.data_dir):
            os.mkdir(self.data_dir)
        pickle.dump(self.players, open(f"{self.data_dir}/players.pkl", "wb"))
        pickle.dump(self.history, open(f"{self.data_dir}/history.pkl", "wb"))
        pickle.dump(self.username_map, open(f"{self.data_dir}/username_map.pkl", "wb"))

    def add_player(self, name, r0=1500):
        if name in self.players.keys():
            raise KeyError("{name} already exists")
        self.players[name] = self.env.Rating(mu=r0)
        self._save_history()

    def rate(self, names, ranks=None):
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
        if name not in self.players.keys():
            raise KeyError("Name not found")
        return round(self.players[name].mu)

    def undo(self, num_commands=1):
        if len(self.history) < num_commands + 1:
            raise ValueError("No history")
        print('not undoed')
        print(self.players)
        print(self.history)
        self.players = copy.deepcopy(self.history[len(self.history) - num_commands - 1])
        self.history = self.history[:len(self.history) - num_commands]
        print('undoed')
        print(self.players)
        print(self.history)

    def add_username(self, pid, username):
        self.username_map[pid] = username
        self._save_history()

