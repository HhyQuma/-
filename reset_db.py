# reset_db.py
import random
from datetime import datetime, timedelta
from app import app, db
from models import User, Item, Post, Order
from sqlalchemy import text
from werkzeug.security import generate_password_hash


def random_past_time(days=30):
    """生成过去N天内的随机时间"""
    end = datetime.now()
    start = end - timedelta(days=days)
    return start + timedelta(seconds=random.randint(0, int((end - start).total_seconds())))


# ==========================================
# 词库：用于生成 300 个不重复的商品标题
# ==========================================
BRANDS = {
    '数码电子': ['iPhone', '华为', '小米', '索尼', '罗技', '雷蛇', 'iPad', 'MacBook', 'Switch', '佳能', '联想', '戴尔'],
    '教材书籍': ['考研', '雅思', '托福', '高等数学', '线性代数', 'C++', 'Java', 'Python', '经济学', '心理学', '三体',
                 '哈利波特'],
    '生活电器': ['戴森', '小米', '苏泊尔', '九阳', '飞利浦', '公牛', '美的', '格力', '海尔'],
    '运动健身': ['耐克', '阿迪达斯', '李宁', '斯伯丁', '尤尼克斯', '捷安特', '美利达', '迪卡侬'],
    '美妆护肤': ['SK-II', '雅诗兰黛', '兰蔻', 'MAC', 'YSL', '香奈儿', '迪奥', '完美日记', '花西子'],
    '其他': ['吉他', '尤克里里', '滑板', '书包', '行李箱', '帐篷', '手办', '高达']
}

PRODUCTS = {
    '数码电子': ['13 Pro', '14 Pro', 'Air 5', 'Pro 14', '无线耳机', '机械键盘', '游戏鼠标', '显示器', '拍立得',
                 '充电宝', '数据线'],
    '教材书籍': ['复习全书', '真题详解', '核心词汇', '教材', '课本', '笔记', '习题集', '原版书'],
    '生活电器': ['台灯', '吹风机', '热水壶', '小风扇', '加湿器', '排插', '电煮锅', '挂烫机'],
    '运动健身': ['篮球', '羽毛球拍', '网球拍', '瑜伽垫', '哑铃', '山地车', '公路车', '运动手环'],
    '美妆护肤': ['神仙水', '小棕瓶', '口红', '粉底液', '眼影盘', '香水', '防晒霜', '洗面奶'],
    '其他': ['入门款', '双肩包', '登机箱', '模型', '周边', '门票', '卡券']
}

ADJECTIVES = ["全新", "99新", "急出", "回血", "闲置", "低价", "包邮", "自用", "女生自用", "毕业出", "仅拆封"]

# 图片关键词映射 (用于生成相关图片)
IMG_KEYWORDS = {
    '数码电子': 'tech,gadget',
    '教材书籍': 'book,library',
    '生活电器': 'appliance,lamp',
    '运动健身': 'sports,fitness',
    '美妆护肤': 'makeup,cosmetics',
    '其他': 'object,bag'
}


def generate_item_data(index, seller_id):
    """生成单个商品数据"""
    category = random.choice(list(BRANDS.keys()))
    brand = random.choice(BRANDS[category])
    product = random.choice(PRODUCTS[category])
    adj = random.choice(ADJECTIVES)

    title = f"{brand} {product} {adj}"
    # 确保标题有一定的随机性后缀，防止完全重复
    if random.random() > 0.5:
        title += f" ({index}号)"

    # 价格生成
    base_price = random.randint(10, 5000)
    price = round(base_price * random.uniform(0.5, 0.9), 1)  # 打折价

    # 决定是否有图 (15% 概率无图，测试默认占位符)
    has_image = random.random() > 0.15

    # 生成唯一图片URL (使用 LoremFlickr 的 lock 参数)
    # lock={index} 确保每张图都不一样
    if has_image:
        keyword = IMG_KEYWORDS[category]
        image_url = f"https://loremflickr.com/600/600/{keyword}?lock={index}"
    else:
        image_url = ""

    return {
        "title": title,
        "description": f"出闲置 {title}，成色如图，功能一切正常。购买前请私信，支持校内面交。",
        "price": price,
        "original_price": base_price,
        "condition": random.choice(["全新", "99新", "9成新", "8成新"]),
        "category": category,
        "campus": random.choice(["北区", "西区", "东区"]),
        "location": "校内",
        "seller_id": seller_id,
        "image_url": image_url,
        "created_at": random_past_time(days=45),
        "is_pinned": (index < 12),  # 前12个置顶
        "views": random.randint(5, 1000)
    }


def reset_database():
    print("⏳ 正在重置数据库 (v5.0 300张不重复图片版)...")

    with app.app_context():
        # 1. 清空旧表
        try:
            print("💥 正在删除旧表...")
            with db.engine.begin() as conn:
                conn.execute(text("SET FOREIGN_KEY_CHECKS = 0;"))
                tables = [
                    'followers', 'report_image', 'report', 'feedback_image', 'feedback',
                    'item_message', 'review', 'order', 'item_image', 'comment_likes',
                    'post_likes', 'post_comment', 'post_image', 'post', 'favorites',
                    'message', 'notification', 'item', 'user'
                ]
                for t in tables:
                    conn.execute(text(f"DROP TABLE IF EXISTS `{t}`;"))
                conn.execute(text("SET FOREIGN_KEY_CHECKS = 1;"))
        except Exception as e:
            print(f"⚠️ 删除出错: {e}")

        # 2. 创建新表
        print("🏗️  正在创建新表...")
        db.create_all()

        # ==========================================
        # 3. 生成用户
        # ==========================================
        print("🌱 正在生成用户 (密码统一: 111111)...")
        users_to_add = []

        # 管理员
        root = User(email="root@hbut.edu.cn", username="Root管理员", password=generate_password_hash("root123"),
                    college="行政处", grade="教职工", is_verified=True, is_admin=True, is_super_admin=True,
                    avatar_id=99, last_login=datetime.now())
        admin = User(email="admin@hbut.edu.cn", username="普通管理员", password=generate_password_hash("admin123"),
                     college="学生会", grade="2022级", is_verified=True, is_admin=True, avatar_id=88,
                     last_login=datetime.now())
        users_to_add.extend([root, admin])

        # 50个测试用户
        colleges = ["计算机学院", "机械学院", "电气学院", "艺设学院", "经管学院", "外国语学院"]
        dorms = ["北苑 1 栋", "北苑 6 栋", "西苑 3 栋", "东区 2 栋", "新研究生公寓"]

        for i in range(1, 51):
            u = User(
                email=f"user{i}@test.com",
                username=f"同学{i}号",
                password=generate_password_hash("111111"),
                college=random.choice(colleges),
                dorm=random.choice(dorms),
                grade=random.choice(["2021级", "2022级", "2023级", "2024级"]),
                is_verified=True,
                avatar_id=random.randint(1, 100),
                last_login=random_past_time(days=7)
            )
            users_to_add.append(u)

        db.session.add_all(users_to_add)
        db.session.commit()
        all_users = User.query.all()
        print(f"  - 用户生成完毕，共 {len(all_users)} 人")

        # ==========================================
        # 4. 生成 300 件商品 (唯一图片)
        # ==========================================
        print("🌱 正在生成 300 件商品 (图片不重复)...")
        items_to_add = []

        # 循环生成 300 个
        for i in range(1, 301):
            seller = random.choice(all_users[2:])
            data = generate_item_data(i, seller.id)

            item = Item(
                title=data['title'],
                description=data['description'],
                price=data['price'],
                original_price=data['original_price'],
                condition=data['condition'],
                category=data['category'],
                campus=data['campus'],
                location=data['location'],
                seller_id=data['seller_id'],
                image_url=data['image_url'],
                created_at=data['created_at'],
                is_pinned=data['is_pinned'],
                views=data['views']
            )
            items_to_add.append(item)

        db.session.add_all(items_to_add)
        db.session.commit()
        all_items = Item.query.all()

        # ==========================================
        # 5. 生成 100 条帖子
        # ==========================================
        print("🌱 正在生成社区动态...")
        POST_TOPICS = [
            ("日常吐槽", "今天食堂的饭真难吃..."),
            ("失物招领", "谁的校园卡丢在操场了？"),
            ("求助打听", "求问期末考试重点！"),
            ("校园活动", "周末有一起打球的吗？"),
            ("求组队", "王者荣耀缺个辅助。")
        ]

        posts_to_add = []
        for i in range(100):
            author = random.choice(all_users[2:])
            topic = random.choice(POST_TOPICS)
            p = Post(
                content=f"{topic[1]} (测试动态 #{i})",
                topic=topic[0],
                author_id=author.id,
                created_at=random_past_time(days=20),
                is_pinned=(i < 3)
            )
            posts_to_add.append(p)
        db.session.add_all(posts_to_add)
        db.session.commit()

        # ==========================================
        # 6. 生成订单
        # ==========================================
        print("🌱 正在生成历史订单...")
        for i in range(50):
            target_item = random.choice(all_items)
            buyer = random.choice(all_users[2:])

            if buyer.id != target_item.seller_id and target_item.status == 'on_sale':
                target_item.status = 'sold'
                target_item.stock = 0
                order = Order(
                    buyer_id=buyer.id,
                    seller_id=target_item.seller_id,
                    item_id=target_item.id,
                    amount=target_item.price,
                    quantity=1,
                    status='completed',
                    created_at=random_past_time(days=30)
                )
                db.session.add(order)

        db.session.commit()

        print(f"✅ 数据库重置完成！")
        print(f"🔑 最高管理员: root@hbut.edu.cn / root123")
        print(f"🔑 普通管理员: admin@hbut.edu.cn / admin123")
        print(f"🔑 测试用户: user1@test.com ... / 111111")


if __name__ == '__main__':
    reset_database()