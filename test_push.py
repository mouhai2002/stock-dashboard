import requests

# ⚠️ 重点：把下面引号里的内容，换成你刚才在网页上复制的 SCT 开头的长代码！
SEND_KEY = "SCT484775TIfT1jLQqzvQq9Rk49v3zVERv"

title = "股票监控通道测试"
content = "太棒了！你的股票监控推送通道已经彻底打通！\n以后有异动就会发到这里。"

url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
body = {
    "title": title,
    "desp": content
}

response = requests.post(url, data=body)
print(f"推送结果: {response.json()}")