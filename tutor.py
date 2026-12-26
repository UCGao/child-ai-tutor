"""儿童个性化 AI 教学助手 第一版（离线演示，不接 API）
运行：streamlit run tutor.py
"""
import json
import re
from pathlib import Path

import streamlit as st

FILE = Path(__file__).with_name("profile.json")
TONES = {"温柔鼓励": "没关系，慢慢来。", "活泼有趣": "好嘞，出发探险啦！🚀", "耐心引导": "我们一步一步想。"}
LEVELS = ["很简单", "适中", "多讲一点"]
DEFAULT = {"name": "小朋友", "age": 7, "interest": "恐龙", "tone": "温柔鼓励",
           "level": 1, "fun": 1, "guide": True,
           "counts": {"hard": 0, "easy": 0, "fun": 0}, "log": []}

# 内置知识：关键词 -> (很简单, 适中, 多讲一点, 引导提问)
KNOWLEDGE = {
    "彩虹": ("太阳光穿过小水珠，就分出了好多颜色。",
           "阳光里藏着很多颜色。雨后空中的小水珠让光拐弯，颜色就分开了。",
           "阳光进入水珠时会折射，在里面反射一次再出来。不同颜色拐弯的角度不一样，所以排成了彩虹。",
           "你通常在下雨前还是下雨后看到彩虹？"),
    "下雨": ("天上的小水滴变重了，就掉下来。",
           "水受热变成水汽飞上天，遇冷变成云，水滴太重就落下来。",
           "太阳让水蒸发，水汽升高后遇冷凝结成小水滴或冰晶，聚成云；它们越长越大，托不住时就形成降水。",
           "烧开水时，锅盖上为什么会有水珠？"),
    "恐龙": ("恐龙是很久很久以前的动物。",
           "恐龙生活在几千万年到两亿多年前，我们靠化石认识它们。",
           "大多数恐龙在约6600万年前灭绝，小行星撞击是重要原因。今天的鸟类是恐龙的后代。",
           "猜一猜，科学家是靠什么知道恐龙长什么样的？"),
    "月亮": ("月亮自己不发光，是太阳照亮了它。",
           "月亮反射太阳光。它绕着地球转，我们看到亮的部分会变化。",
           "月球绕地球一圈，太阳照亮的那一半朝向我们的部分不断变化，于是有了新月、半月和满月。",
           "你见过的月亮都是什么形状的？"),
}


def load():
    data = json.loads(json.dumps(DEFAULT))
    try:
        data.update(json.loads(FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save(p):
    FILE.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")


def adapt(p, signal):
    """同一种反馈累计两次才调整，避免一次误点就改风格。"""
    p["counts"][signal] += 1
    if p["counts"][signal] < 2:
        return "记下啦，我会留意。"
    p["counts"] = {"hard": 0, "easy": 0, "fun": 0}
    key, step, why = {"hard": ("level", -1, "两次觉得难，讲得更简单"),
                      "easy": ("level", 1, "两次觉得简单，多讲一点"),
                      "fun": ("fun", 1, "两次想要更有趣，增加趣味")}[signal]
    new = min(2, max(0, p[key] + step))
    if new == p[key]:
        return "已经调到头啦。"
    p[key] = new
    p["log"].append(why)
    return "我调整好了：" + why


def build_prompt(p):
    """以后接大模型时，把这段作为 system prompt。"""
    fun = ["少用比喻和表情", "适当用比喻", "多用故事、比喻和表情"][p["fun"]]
    guide = "先提一个小问题引导思考，再给答案" if p["guide"] else "直接回答，再举一个例子"
    return (f"你是儿童学习助手。对象：{p['name']}，{p['age']}岁，喜欢{p['interest']}。\n"
            f"语气：{p['tone']}。详细程度：{LEVELS[p['level']]}。{fun}。\n"
            f"回答方式：{guide}。\n"
            "要求：内容准确，不知道就直说；不索要个人信息；"
            "遇到危险或让人难过的事，请孩子告诉信任的大人。")


def solve(q):
    text = q.replace("加", "+").replace("减", "-").replace("乘以", "*").replace("乘", "*")
    text = text.replace("除以", "/").replace("×", "*").replace("÷", "/")
    m = re.search(r"(\d{1,4})\s*([+\-*/])\s*(\d{1,4})", text)
    if not m:
        return None
    a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
    if op == "/" and b == 0:
        return ("0 不能做除数哦。",) * 3 + ("把糖分给 0 个人，能分吗？",)
    result = {"+": a + b, "-": a - b, "*": a * b}.get(op)
    if op == "/":
        result = a // b if a % b == 0 else f"{a // b} 余 {a % b}"
    hint = {"+": "把两堆合在一起，一共有几个？", "-": "从第一个数里拿走第二个数，还差多少？",
            "*": f"想一想：{b} 个 {a} 加起来是多少？", "/": f"{a} 个平均分成 {b} 份，每份几个？"}[op]
    ans = f"答案是 {result}。"
    return (ans, ans + hint.replace("？", "。"), f"{ans}算法是 {a} {op.replace('*', '×').replace('/', '÷')} {b}。", hint)


def reply(p, q):
    if any(w in q for w in ("不懂", "太难", "听不明白")):
        msg = adapt(p, "hard")
        return f"没关系，不懂就问很棒。{msg}", None
    found = solve(q) or next((v for k, v in KNOWLEDGE.items() if k in q), None)
    if not found:
        return "这个问题演示版还不会。可以问我：彩虹、下雨、恐龙、月亮，或者 3+5 这样的算术。", None
    answer = found[p["level"]]
    if p["fun"] == 2:
        answer += f" 🌟 想象一只喜欢{p['interest']}的小伙伴正和你一起研究呢！"
    elif p["fun"] == 1:
        answer += " 😊"
    opening = TONES[p["tone"]]
    if p["guide"]:
        return f"{opening}先想一想：{found[3]}", answer
    return f"{opening}{answer}", None


st.set_page_config(page_title="小小问号", page_icon="❓")
st.markdown("""<style>
.stApp p {font-size:1.15rem; line-height:1.8}
.stButton button {min-height:3rem; border-radius:1.5rem; width:100%}
</style>""", unsafe_allow_html=True)

p = load()
s = st.session_state
s.setdefault("chat", [])
s.setdefault("pending", None)

with st.sidebar:
    st.header("家长设置")
    with st.form("settings"):
        name = st.text_input("昵称（不要填真名）", p["name"])
        age = st.number_input("年龄", 4, 12, p["age"])
        interest = st.text_input("兴趣", p["interest"])
        tone = st.selectbox("语气", list(TONES), list(TONES).index(p["tone"]))
        level = st.selectbox("详细程度", LEVELS, p["level"])
        fun = st.slider("趣味程度", 0, 2, p["fun"])
        guide = st.checkbox("先引导思考，再给答案", p["guide"])
        if st.form_submit_button("保存设置"):
            p.update(name=name, age=int(age), interest=interest, tone=tone,
                     level=LEVELS.index(level), fun=fun, guide=guide,
                     counts={"hard": 0, "easy": 0, "fun": 0})
            save(p)
            st.success("已保存")
    if st.button("清空档案和对话"):
        save(DEFAULT)
        s.chat, s.pending = [], None
        st.rerun()

st.title("小小问号")
st.write(f"{p['name']}，今天想知道什么？")

quick = None
for col, text in zip(st.columns(3), ["彩虹怎么来的", "为什么下雨", "3+5"]):
    if col.button(text):
        quick = text

q = st.chat_input("在这里输入问题") or quick
if q:
    text, pending = reply(p, q)
    s.chat += [("user", q), ("assistant", text)]
    s.pending = pending
    save(p)

for role, text in s.chat:
    st.chat_message(role).write(text)

if s.pending and st.button("我想好了，看答案"):
    s.chat.append(("assistant", s.pending))
    s.pending = None
    st.rerun()

if s.chat:
    for col, (label, signal) in zip(st.columns(3), [("太难了", "hard"), ("太简单", "easy"), ("更有趣点", "fun")]):
        if col.button(label):
            s.chat.append(("assistant", adapt(p, signal)))
            save(p)
            st.rerun()

with st.expander("给答辩老师看：AI 是怎么适应的"):
    st.write("当前个性化提示词")
    st.code(build_prompt(p), language=None)
    st.write("调整记录：" + ("；".join(p["log"][-5:]) or "还没有调整"))
