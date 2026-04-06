import re
import pandas as pd
import pdfplumber
import io

class DataParser:
    # Patterns for Instagram Accounts (Strict username rules)
    ACCOUNT_PATTERN = re.compile(r'^([a-zA-Z0-9._]{1,30})[:,\s\t]+([a-zA-Z0-9._!@#$%^&*()]+)$')
    
    # Patterns for Proxies (Supporting Hostnames & IPs)
    PROXY_PATTERN = re.compile(r'(?:(?:http|socks[45]):\/\/(.+):(.+)@(.+):(\d+))|(?:([a-zA-Z0-9.-]+):(\d+)(?::(.+):(.+))?)')

    @staticmethod
    def is_port(value):
        try:
            p = int(value)
            return 1 <= p <= 65535
        except:
            return False

    @staticmethod
    def parse_text(content):
        """Extracts accounts and proxies from raw text using regex."""
        accounts = []
        proxies = []
        
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if not line or len(line) < 5: continue
            
            # 1. Try Proxy first (URI format)
            match = re.search(r'(?:http|socks[45]):\/\/(.+):(.+)@(.+):(\d+)', line)
            if match:
                proxies.append(f"http://{match.group(1)}:{match.group(2)}@{match.group(3)}:{match.group(4)}")
                continue

            # 2. Try Raw Proxy format (host:port:user:pass or host:port)
            parts = line.replace(',', ':').replace(' ', ':').split(':')
            if len(parts) >= 2 and DataParser.is_port(parts[1]):
                if len(parts) >= 4:
                    proxies.append(f"http://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}")
                else:
                    proxies.append(f"http://{parts[0]}:{parts[1]}")
                continue

            # 3. Handle user:pass@host:port (Alternative format)
            alt_proxy = re.search(r'(.+):(.+)@(.+):(\d+)', line)
            if alt_proxy and DataParser.is_port(alt_proxy.group(4)):
                proxies.append(f"http://{alt_proxy.group(1)}:{alt_proxy.group(2)}@{alt_proxy.group(3)}:{alt_proxy.group(4)}")
                continue

            # 4. Try Account (Only if it doesn't look like a proxy)
            acc_match = DataParser.ACCOUNT_PATTERN.search(line)
            if acc_match:
                # Basic check: if password looks like a port, move with caution
                if not DataParser.is_port(acc_match.group(2)):
                    accounts.append({"username": acc_match.group(1), "password": acc_match.group(2)})
        
        return accounts, proxies

    @staticmethod
    def from_file(file_bytes, filename):
        """Dispatches to the correct parser based on file extension."""
        ext = filename.split('.')[-1].lower()
        text_content = ""

        if ext in ['xlsx', 'xls', 'csv']:
            df = pd.read_excel(io.BytesIO(file_bytes)) if ext != 'csv' else pd.read_csv(io.BytesIO(file_bytes))
            # Convert entire dataframe to a giant string for regex scanning
            text_content = df.to_csv(index=False, sep=' ')
            
        elif ext == 'pdf':
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                text_content = "\n".join([page.extract_text() or "" for page in pdf.pages])
                
        else: # Default to plain text (txt, json, etc)
            text_content = file_bytes.decode('utf-8', errors='ignore')

        return DataParser.parse_text(text_content)
