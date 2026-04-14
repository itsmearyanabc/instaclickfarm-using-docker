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
        """Extracts accounts and proxies from raw text with detailed reporting."""
        results = {
            "accounts": [],
            "proxies": [],
            "stats": {"raw_lines": 0, "parsed": 0}
        }
        
        lines = content.split('\n')
        results["stats"]["raw_lines"] = len(lines)

        for line in lines:
            line = line.strip()
            if not line or len(line) < 5: continue
            
            parsed = False
            
            # 1. Try Proxy first (URI format)
            match = re.search(r'((?:http|socks[45]):\/\/.+:.+@.+:\d+)', line)
            if match:
                results["proxies"].append({
                    "raw": line,
                    "url": match.group(1),
                    "type": "proxy_uri"
                })
                parsed = True

            # 2. Try Raw Proxy format (host:port:user:pass or host:port)
            if not parsed:
                parts = line.replace(',', ':').replace(' ', ':').split(':')
                if len(parts) >= 2 and DataParser.is_port(parts[1]):
                    host, port = parts[0], parts[1]
                    if len(parts) >= 4:
                        user, pw = parts[2], parts[3]
                        url = f"http://{user}:{pw}@{host}:{port}"
                    else:
                        url = f"http://{host}:{port}"
                    results["proxies"].append({
                        "raw": line,
                        "url": url,
                        "type": "proxy_raw"
                    })
                    parsed = True

            # 3. Handle user:pass@host:port
            if not parsed:
                alt_proxy = re.search(r'(.+):(.+)@(.+):(\d+)', line)
                if alt_proxy and DataParser.is_port(alt_proxy.group(4)):
                    results["proxies"].append({
                        "raw": line,
                        "url": f"http://{alt_proxy.group(1)}:{alt_proxy.group(2)}@{alt_proxy.group(3)}:{alt_proxy.group(4)}",
                        "type": "proxy_at"
                    })
                    parsed = True

            # 4. Try Account
            if not parsed:
                acc_match = DataParser.ACCOUNT_PATTERN.search(line)
                if acc_match and not DataParser.is_port(acc_match.group(2)):
                    results["accounts"].append({
                        "raw": line,
                        "username": acc_match.group(1),
                        "password": acc_match.group(2)
                    })
                    parsed = True
            
            if parsed:
                results["stats"]["parsed"] += 1
        
        return results

    @staticmethod
    def from_file(file_bytes, filename):
        """Dispatches to the correct parser and returns grouped results."""
        ext = filename.split('.')[-1].lower()
        text_content = ""

        try:
            if ext in ['xlsx', 'xls', 'csv']:
                df = pd.read_excel(io.BytesIO(file_bytes)) if ext != 'csv' else pd.read_csv(io.BytesIO(file_bytes))
                text_content = df.to_csv(index=False, sep=' ')
            elif ext == 'pdf':
                with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                    text_content = "\n".join([page.extract_text() or "" for page in pdf.pages])
            else:
                text_content = file_bytes.decode('utf-8', errors='ignore')
        except Exception as e:
            text_content = f"Error reading file: {str(e)}"

        return DataParser.parse_text(text_content)
