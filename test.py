import requests

url = "http://localhost:11434/api/chat"
data = {
    "model": "qwen3.5:9b",
    "messages": [{"role": "user", "content": "测试回复"}],
    "stream": False
}

resp = requests.post(url, json=data)
print("状态码:", resp.status_code)
print("完整返回内容:", resp.text)