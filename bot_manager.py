import multiprocessing
import json
import os
import time
import redis
from instapy import InstaPy
from utils.parser import DataParser

class BotManager:
    def __init__(self):
        redis_host = os.getenv('REDIS_HOST', 'redis')
        try:
            self.redis = redis.Redis(host=redis_host, port=6379, decode_responses=True, db=0)
            self.redis.ping()
        except redis.ConnectionError:
            # Fallback to localhost if not running in production docker env
            self.redis = redis.Redis(host='localhost', port=6378, decode_responses=True, db=0)
            
        self.active_processes = {}
        
        # Initialize empty lists in Redis if they don't exist
        if not self.redis.exists('accounts'):
            self.redis.set('accounts', json.dumps([]))
        if not self.redis.exists('proxies'):
            self.redis.set('proxies', json.dumps([]))

    def get_accounts(self):
        data = self.redis.get('accounts')
        return json.loads(data) if data else []

    def get_proxies(self):
        data = self.redis.get('proxies')
        return json.loads(data) if data else []

    def update_accounts(self, accounts):
        self.redis.set('accounts', json.dumps(accounts))

    def update_proxies(self, proxies):
        self.redis.set('proxies', json.dumps(proxies))

    def run_bot(self, username, password, proxy, hashtags, amount, target_url=None):
        print(f"[{username}] Starting bot instance (Proxy: {proxy})")
        try:
            bot = InstaPy(username=username, password=password, proxy=proxy, nogui=True, selenium_local_session=False)
            bot.set_selenium_remote_session(selenium_url='http://selenium:4444/wd/hub')
            bot.login()
            
            if target_url:
                print(f"[{username}] Targeted Boost: Navigating to {target_url}")
                bot.browser.get(target_url)
                time.sleep(5) # Allow page to load
                from instapy.like_util import like_image
                liked = like_image(bot.browser)
                print(f"[{username}] {'Liked successfully' if liked else 'Already liked/Failed'}")
            else:
                bot.set_do_comment(True, percentage=15)
                bot.set_comments(['Incredible!', 'Outstanding post!', 'Love the vibe!'])
                if hashtags:
                    bot.like_by_tags(hashtags, amount=amount)
            
            bot.end()
            print(f"[{username}] Session completed successfully.")
        except Exception as e:
            print(f"[{username}] Bot Exception: {str(e)}")

    def start_bot(self, username, hashtags=None, amount=50, target_url=None):
        if username in self.active_processes and self.active_processes[username].is_alive():
            return {"status": "error", "message": f"Bot for {username} is already active"}

        accounts = self.get_accounts()
        account = next((acc for acc in accounts if acc['username'] == username), None)
        
        if not account:
            return {"status": "error", "message": "Account target not found in pool"}

        proxy = account.get('proxy')
        if not proxy:
            proxies = self.get_proxies()
            if proxies:
                import random
                proxy = random.choice(proxies)

        process = multiprocessing.Process(
            target=self.run_bot, 
            args=(account['username'], account['password'], proxy, hashtags, amount, target_url)
        )
        process.start()
        self.active_processes[username] = process
        
        return {"status": "success", "message": f"Worker deployed for {username}"}

    def stop_bot(self, username):
        if username in self.active_processes:
            process = self.active_processes[username]
            if process.is_alive():
                process.terminate()
                process.join()
                del self.active_processes[username]
                return {"status": "success", "message": f"Bot for {username} stopped"}
        return {"status": "error", "message": f"Bot for {username} is not running"}

    def get_active_bots(self):
        active = []
        for username, process in list(self.active_processes.items()):
            if process.is_alive():
                active.append(username)
            else:
                del self.active_processes[username]
        return active
