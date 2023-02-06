from selenium import webdriver
from selenium.webdriver.common.by import By
import time
import pickle
# url = "https://pk.101weiqi.com/pk/door/room/309371" #'https://pk.101weiqi.com/pk/door/room/266434/' an unstarted room for testing
browser = webdriver.Firefox()


class Loader101:
    def __init__(self, data_dir=None):
        self.browser = webdriver.Firefox()
        self.data_dir = data_dir
        # if data_dir is None:
        #     self.username_map = {}
        # else:
        #     try:
        #         self.username_map = pickle.load(open(f"{data_dir}/username_map.pkl", "rb"))
        #     except FileNotFoundError:
        #         self.username_map = {}

    # def add_username(self, id_bot, id_101):
    #     self.username_map[id_101] = id_bot
    #     if self.data_dir is not None:
    #         pickle.dump(self.username_map, open(f"{self.data_dir}/username_map.pkl", "wb"))

    def get_list(self, url):
        self.browser.get(url)
        nameList = []
        attempts = 0
        while not nameList and attempts < 15: #now waiting for redirect takes a more appropriate amount of time, retrying until success or giving up
            time.sleep(0.5)   # 3 second delay
            nameList = self.browser.find_elements(By.CLASS_NAME, 'sc-brCFrO.llgNfC')
            attempts += 1

        if attempts == 15 and not nameList:
            print("no scoreboard found, room didn't finish battle or other redirect error")
            # browser.close()
            raise FileNotFoundError

        winLossList = self.browser.find_elements(By.CLASS_NAME, 'sc-fIavCj.hgGkLI')
        recordList = []
        i = 0
        for element in nameList:
            record = [element.text, winLossList[i].text, winLossList[i+1].text]
            recordList.append(record)
            i+=2
        # return recordList
        return self.convert_to_ranks(recordList)

    def convert_to_ranks(self, recordList):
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
