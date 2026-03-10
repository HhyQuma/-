# models.py
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from sqlalchemy.sql import func

db = SQLAlchemy()

# ================= 关联表 =================
favorites = db.Table('favorites',
                     db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                     db.Column('item_id', db.Integer, db.ForeignKey('item.id'), primary_key=True),
                     mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci'
                     )

post_likes = db.Table('post_likes',
                      db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                      db.Column('post_id', db.Integer, db.ForeignKey('post.id'), primary_key=True),
                      mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci'
                      )

comment_likes = db.Table('comment_likes',
                         db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                         db.Column('comment_id', db.Integer, db.ForeignKey('post_comment.id'), primary_key=True),
                         mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci'
                         )

followers = db.Table('followers',
                     db.Column('follower_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                     db.Column('followed_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                     mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci'
                     )


# ================= 模型定义 =================

class Message(db.Model):
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    recipient_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    body = db.Column(db.String(500), nullable=True)
    msg_type = db.Column(db.String(10), default='text')
    image_url = db.Column(db.String(200))
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)
    sender = db.relationship('User', foreign_keys=[sender_id], backref='sent_messages')
    recipient = db.relationship('User', foreign_keys=[recipient_id], backref='received_messages')


class Notification(db.Model):
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    content = db.Column(db.String(255), nullable=False)
    related_link = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)
    user = db.relationship('User', backref='notifications')


class Review(db.Model):
    __tablename__ = 'review'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    reviewer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reviewer = db.relationship('User', foreign_keys=[reviewer_id], backref='reviews_written')
    seller = db.relationship('User', foreign_keys=[seller_id], backref='reviews_received')


class Order(db.Model):
    __tablename__ = 'order'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    buyer = db.relationship('User', foreign_keys=[buyer_id], backref='orders_bought')
    seller = db.relationship('User', foreign_keys=[seller_id], backref='orders_sold')
    item = db.relationship('Item', backref='orders')
    review = db.relationship('Review', backref='order', uselist=False)


class ItemMessage(db.Model):
    __tablename__ = 'item_message'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref='item_messages')


class User(UserMixin, db.Model):
    __tablename__ = 'user'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    contact_info = db.Column(db.String(100))
    college = db.Column(db.String(50))
    dorm = db.Column(db.String(50))
    grade = db.Column(db.String(20))
    avatar_id = db.Column(db.Integer, default=1)
    avatar_url = db.Column(db.String(200))
    payment_qr = db.Column(db.String(200))

    # === 认证相关字段 ===
    verification_status = db.Column(db.String(20), default='unverified') # unverified, pending, verified, rejected
    verification_image = db.Column(db.String(200))
    is_verified = db.Column(db.Boolean, default=False)

    is_admin = db.Column(db.Boolean, default=False)
    is_super_admin = db.Column(db.Boolean, default=False)

    is_banned = db.Column(db.Boolean, default=False)
    ban_reason = db.Column(db.String(255))

    last_login = db.Column(db.DateTime, default=datetime.utcnow)
    muted_until = db.Column(db.DateTime, nullable=True)
    mute_reason = db.Column(db.String(255))

    items = db.relationship('Item', backref='seller', lazy=True, cascade='all, delete-orphan')
    favorited_items = db.relationship('Item', secondary=favorites, backref=db.backref('favorited_by', lazy='dynamic'))
    followed = db.relationship('User', secondary=followers, primaryjoin=(followers.c.follower_id == id),
                               secondaryjoin=(followers.c.followed_id == id),
                               backref=db.backref('followers', lazy='dynamic'), lazy='dynamic')

    @property
    def avatar_link(self):
        if self.avatar_url:
            return f"/static/{self.avatar_url}"
        else:
            return f"https://ui-avatars.com/api/?name={self.username}&background=random&rounded=true&size=128&seed={self.avatar_id}"

    @property
    def credit_score(self):
        result = db.session.query(func.avg(Review.rating)).filter(Review.seller_id == self.id).scalar()
        if result: return round(result, 1)
        return 5.0

    @property
    def review_count(self):
        return Review.query.filter_by(seller_id=self.id).count()

    @property
    def received_likes_count(self):
        total = 0
        for post in self.posts: total += post.like_count
        return total

    @property
    def followers_count(self):
        return self.followers.count()

    @property
    def following_count(self):
        return self.followed.count()

    @property
    def is_muted(self):
        if self.muted_until and self.muted_until > datetime.utcnow():
            return True
        return False

    def follow(self, user):
        if not self.is_following(user): self.followed.append(user)

    def unfollow(self, user):
        if self.is_following(user): self.followed.remove(user)

    def is_following(self, user):
        return self.followed.filter(followers.c.followed_id == user.id).count() > 0

    def new_messages(self):
        return Message.query.filter_by(recipient_id=self.id, is_read=False).count()

    def new_notifications(self):
        return Notification.query.filter_by(user_id=self.id, is_read=False).count()


class Item(db.Model):
    __tablename__ = 'item'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    original_price = db.Column(db.Float)
    condition = db.Column(db.String(20), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    campus = db.Column(db.String(50))
    location = db.Column(db.String(100))
    image_url = db.Column(db.String(200), default='https://via.placeholder.com/300')
    status = db.Column(db.String(20), default='on_sale')
    views = db.Column(db.Integer, default=0)
    is_pinned = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    stock = db.Column(db.Integer, default=1)
    messages = db.relationship('ItemMessage', backref='item', lazy=True, cascade='all, delete-orphan')
    images = db.relationship('ItemImage', backref='item', lazy=True, cascade='all, delete-orphan')

    def refresh(self): self.created_at = datetime.utcnow()


class ItemImage(db.Model):
    __tablename__ = 'item_image'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(200), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)


class Post(db.Model):
    __tablename__ = 'post'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    topic = db.Column(db.String(50), default='日常')
    is_pinned = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    author = db.relationship('User', backref=db.backref('posts', lazy=True))
    comments = db.relationship('PostComment',
                               primaryjoin="and_(PostComment.post_id==Post.id, PostComment.parent_id==None)",
                               backref='post', lazy=True, cascade='all, delete-orphan')
    likers = db.relationship('User', secondary=post_likes, backref=db.backref('liked_posts', lazy='dynamic'))
    images = db.relationship('PostImage', backref='post', lazy=True, cascade='all, delete-orphan')

    @property
    def like_count(self): return len(self.likers)

    @property
    def comment_count(self): return PostComment.query.filter_by(post_id=self.id).count()


class PostImage(db.Model):
    __tablename__ = 'post_image'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(200), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)


class PostComment(db.Model):
    __tablename__ = 'post_comment'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(500), nullable=False)
    is_pinned = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('post_comment.id'))
    author = db.relationship('User', backref='post_comments')
    likers = db.relationship('User', secondary=comment_likes, backref=db.backref('liked_comments', lazy='dynamic'))
    replies = db.relationship('PostComment', backref=db.backref('parent', remote_side=[id]), lazy=True,
                              cascade='all, delete-orphan')

    @property
    def like_count(self): return len(self.likers)


class Feedback(db.Model):
    __tablename__ = 'feedback'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    feedback_type = db.Column(db.String(20), default='suggestion')
    content = db.Column(db.Text, nullable=False)
    page_context = db.Column(db.String(50), default='other')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='pending')
    images = db.relationship('FeedbackImage', backref='feedback', lazy=True, cascade='all, delete-orphan')
    user = db.relationship('User', backref='feedbacks')


class FeedbackImage(db.Model):
    __tablename__ = 'feedback_image'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(200), nullable=False)
    feedback_id = db.Column(db.Integer, db.ForeignKey('feedback.id'), nullable=False)


class Report(db.Model):
    __tablename__ = 'report'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    target_type = db.Column(db.String(10), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='pending')
    images = db.relationship('ReportImage', backref='report', lazy=True, cascade='all, delete-orphan')
    reporter = db.relationship('User', backref='reports_filed')

    @property
    def target_snapshot(self):
        if self.target_type == 'item':
            item = Item.query.get(self.target_id)
            return f"商品：{item.title}" if item else "商品已删除"
        elif self.target_type == 'post':
            post = Post.query.get(self.target_id)
            return f"动态：{post.content[:20]}..." if post else "动态已删除"
        return "未知对象"


class ReportImage(db.Model):
    __tablename__ = 'report_image'
    __table_args__ = {'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(200), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('report.id'), nullable=False)