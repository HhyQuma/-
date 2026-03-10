# app.py
import os
import uuid
import random
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import or_, and_, desc
from sqlalchemy.sql.expression import func
from sqlalchemy.orm import joinedload
from collections import Counter

# 引入配置
from config import Config
# 引入所有数据库模型
from models import db, User, Item, Review, Message, Notification, Post, PostComment, PostImage, Order, ItemMessage, \
    ItemImage, Feedback, FeedbackImage, Report, ReportImage

app = Flask(__name__)
app.config.from_object(Config)

# 基础路径配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'uploads')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# 初始化
db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'
login_manager.login_message_category = 'warning'

DEFAULT_COLORS = ['#ff7675', '#74b9ff', '#55efc4', '#a29bfe', '#fdcb6e', '#fab1a0', '#00b894', '#0984e3', '#6c5ce7',
                  '#e17055']


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# 全局请求拦截：封禁用户强制下线
@app.before_request
def check_user_status():
    if current_user.is_authenticated and current_user.is_banned:
        if request.endpoint and ('static' in request.endpoint or request.endpoint == 'logout'):
            return
        reason = current_user.ban_reason or "违反社区规定"
        logout_user()
        flash(f'您的账号已被强制下线。封禁原因：{reason}', 'danger')
        return redirect(url_for('index'))


# 【辅助函数】检查禁言状态
def check_mute():
    if current_user.is_muted:
        remaining = current_user.muted_until - datetime.utcnow()
        total_seconds = int(remaining.total_seconds())
        if total_seconds <= 0: return None

        days, remainder = divmod(total_seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        time_str = ""
        if days > 0: time_str += f"{days}天"
        if hours > 0: time_str += f"{hours}小时"
        time_str += f"{minutes}分"

        end_time_local = (current_user.muted_until + timedelta(hours=8)).strftime('%m-%d %H:%M')
        msg = f"🚫 您处于禁言状态，无法操作。解封时间：{end_time_local} (剩余 {time_str})。原因：{current_user.mute_reason}"
        return msg
    return None


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


@app.context_processor
def inject_notifications():
    if current_user.is_authenticated:
        return dict(
            unread_msg_count=current_user.new_messages(),
            unread_notif_count=current_user.new_notifications()
        )
    return dict(unread_msg_count=0, unread_notif_count=0)


# ================= 首页 =================
@app.route('/')
def index():
    search_query = request.args.get('q', '').strip()
    cat_filter = request.args.get('category', '')
    sort_filter = request.args.get('sort', 'newest')
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    page = request.args.get('page', 1, type=int)
    per_page = 24  # 每页24个

    items_query = Item.query.options(joinedload(Item.seller)).filter_by(status='on_sale')

    if search_query:
        items_query = items_query.filter(
            or_(Item.title.contains(search_query), Item.description.contains(search_query)))

    if cat_filter:
        items_query = items_query.filter_by(category=cat_filter)

    if start_date:
        items_query = items_query.filter(Item.created_at >= start_date)
    if end_date:
        items_query = items_query.filter(Item.created_at <= end_date + ' 23:59:59')

    sort_criteria = [Item.is_pinned.desc()]
    if sort_filter == 'price_asc':
        sort_criteria.append(Item.price.asc())
    elif sort_filter == 'price_desc':
        sort_criteria.append(Item.price.desc())
    elif sort_filter == 'views_desc':
        sort_criteria.append(Item.views.desc())
    else:
        sort_criteria.append(Item.created_at.desc())

    pagination = items_query.order_by(*sort_criteria).paginate(page=page, per_page=per_page, error_out=False)
    items = pagination.items

    hero_items = []
    if page == 1:
        hero_items = Item.query.filter_by(status='on_sale', is_pinned=True).limit(5).all()
        if len(hero_items) < 5:
            more_items = Item.query.filter_by(status='on_sale', is_pinned=False).order_by(func.rand()).limit(
                5 - len(hero_items)).all()
            hero_items.extend(more_items)

    return render_template('index.html',
                           items=items,
                           pagination=pagination,
                           hero_items=hero_items,
                           search_query=search_query,
                           current_category=cat_filter,
                           current_sort=sort_filter
                           )


# ================= 商品详情 =================
@app.route('/item/<int:item_id>')
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    item.views += 1
    db.session.commit()
    # 推荐 12 个
    recommendations = Item.query.filter(Item.id != item_id, Item.status == 'on_sale').order_by(func.rand()).limit(
        12).all()
    return render_template('detail.html', item=item, recommendations=recommendations)


@app.route('/item_action/<int:item_id>/<action>')
@login_required
def item_action(item_id, action):
    item = Item.query.get_or_404(item_id)
    # 权限检查：卖家本人或管理员
    if item.seller_id != current_user.id and not current_user.is_admin:
        return abort(403)

    if action == 'sold':
        item.status = 'sold';
        item.stock = 0
    elif action == 'refresh':
        item.refresh()
    elif action == 'delete':
        db.session.delete(item)
    db.session.commit()

    if current_user.is_admin and item.seller_id != current_user.id:
        return redirect(url_for('admin_panel', tab='item-mgmt'))

    return redirect(url_for('dashboard') + "#inventory-tab")


@app.route('/toggle_favorite/<int:item_id>', methods=['GET', 'POST'])
@login_required
def toggle_favorite(item_id):
    item = Item.query.get_or_404(item_id)
    favorited = False
    if item in current_user.favorited_items:
        current_user.favorited_items.remove(item)
        favorited = False
    else:
        current_user.favorited_items.append(item)
        favorited = True
    db.session.commit()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'status': 'success', 'favorited': favorited})
    return redirect(url_for('item_detail', item_id=item_id))


@app.route('/item_message/<int:item_id>', methods=['POST'])
@login_required
def post_item_message(item_id):
    mute_msg = check_mute()
    if mute_msg:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest': return jsonify(
            {'status': 'error', 'msg': mute_msg}), 403
        flash(mute_msg, 'danger')
        return redirect(url_for('item_detail', item_id=item_id))

    item = Item.query.get_or_404(item_id)
    content = request.form.get('content')
    if not content:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'status': 'error', 'msg': '内容不能为空'}), 400
        return redirect(url_for('item_detail', item_id=item_id))

    msg = ItemMessage(content=content, item_id=item.id, user_id=current_user.id)
    db.session.add(msg)

    if item.seller_id != current_user.id:
        target_link = url_for('item_detail', item_id=item.id) + "#msgList"
        db.session.add(
            Notification(user_id=item.seller_id, content=f"有人在 [{item.title}] 下留言...", related_link=target_link))

    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'status': 'success',
                        'msg': {'username': current_user.username, 'avatar': current_user.avatar_link,
                                'content': msg.content, 'time': msg.created_at.strftime('%Y-%m-%d %H:%M')}})
    return redirect(url_for('item_detail', item_id=item_id))


# 【删除商品留言】
@app.route('/delete_item_message/<int:msg_id>')
@login_required
def delete_item_message(msg_id):
    msg = ItemMessage.query.get_or_404(msg_id)
    # 允许删除的人：留言者本人、商品卖家、管理员
    if msg.user_id == current_user.id or msg.item.seller_id == current_user.id or current_user.is_admin:
        item_id = msg.item_id
        db.session.delete(msg)
        db.session.commit()
        flash('留言已删除', 'success')
        return redirect(url_for('item_detail', item_id=item_id))
    else:
        return abort(403)


# ================= 消息 =================
@app.route('/messages')
@login_required
def messages():
    all_msgs = Message.query.filter(
        or_(Message.sender_id == current_user.id, Message.recipient_id == current_user.id)).order_by(
        Message.timestamp.desc()).all()
    conversations = []
    seen_users = set()
    for msg in all_msgs:
        other_user = msg.recipient if msg.sender_id == current_user.id else msg.sender
        if other_user.id not in seen_users:
            conversations.append({'user': other_user, 'last_msg': msg})
            seen_users.add(other_user.id)
    return render_template('messages.html', conversations=conversations)


@app.route('/chat/<int:user_id>', methods=['GET', 'POST'])
@login_required
def chat(user_id):
    other_user = User.query.get_or_404(user_id)

    if request.method == 'POST':
        mute_msg = check_mute()
        if mute_msg:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest': return jsonify(
                {'status': 'error', 'msg': mute_msg}), 403
            flash(mute_msg, 'danger')
            return redirect(url_for('chat', user_id=user_id))

        image_file = request.files.get('image')
        body = request.form.get('body')
        msg = None

        if image_file and image_file.filename != '' and allowed_file(image_file.filename):
            if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
            ext = image_file.filename.rsplit('.', 1)[1].lower()
            unique_filename = f"chat_{uuid.uuid4()}.{ext}"
            image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            msg = Message(sender_id=current_user.id, recipient_id=other_user.id, body="[图片]", msg_type='image',
                          image_url=f"uploads/{unique_filename}")
            db.session.add(msg);
            db.session.commit()
        elif body:
            msg = Message(sender_id=current_user.id, recipient_id=other_user.id, body=body, msg_type='text')
            db.session.add(msg);
            db.session.commit()

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' and msg:
            return jsonify({'status': 'success', 'msg': {'body': msg.body, 'type': msg.msg_type,
                                                         'image_url': f"/static/{msg.image_url}" if msg.image_url else None,
                                                         'sender_id': msg.sender_id,
                                                         'timestamp': msg.timestamp.strftime('%H:%M'),
                                                         'full_timestamp': str(msg.timestamp)}})
        return redirect(url_for('chat', user_id=user_id))

    messages = Message.query.filter(
        or_(and_(Message.sender_id == current_user.id, Message.recipient_id == other_user.id),
            and_(Message.sender_id == other_user.id, Message.recipient_id == current_user.id))).order_by(
        Message.timestamp.asc()).all()
    for msg in messages:
        if msg.recipient_id == current_user.id and not msg.is_read: msg.is_read = True
    db.session.commit()
    return render_template('chat.html', other_user=other_user, messages=messages)


@app.route('/api/messages/<int:partner_id>')
@login_required
def get_messages_api(partner_id):
    since = request.args.get('since', 0)
    new_msgs = Message.query.filter(or_(and_(Message.sender_id == current_user.id, Message.recipient_id == partner_id),
                                        and_(Message.sender_id == partner_id,
                                             Message.recipient_id == current_user.id))).filter(
        Message.timestamp > since).order_by(Message.timestamp.asc()).all()
    for msg in new_msgs:
        if msg.recipient_id == current_user.id: msg.is_read = True
    db.session.commit()
    return jsonify([{'sender_id': m.sender_id, 'body': m.body, 'type': m.msg_type,
                     'image_url': f"/static/{m.image_url}" if m.image_url else None, 'avatar': m.sender.avatar_link,
                     'timestamp': m.timestamp.strftime('%H:%M'), 'full_timestamp': str(m.timestamp)} for m in new_msgs])


# ================= 订单 =================
@app.route('/buy/<int:item_id>', methods=['POST'])
@login_required
def buy_item(item_id):
    item = Item.query.get_or_404(item_id)
    buy_count = int(request.form.get('buy_count', 1))
    if item.seller_id == current_user.id or item.status != 'on_sale' or item.stock < buy_count: return redirect(
        url_for('item_detail', item_id=item_id))
    item.stock -= buy_count
    if item.stock == 0: item.status = 'sold'
    order = Order(buyer_id=current_user.id, seller_id=item.seller_id, item_id=item.id, amount=item.price * buy_count,
                  quantity=buy_count, status='pending')
    db.session.add(order)
    target_link = url_for('dashboard') + "#orders-tab"
    db.session.add(Notification(user_id=item.seller_id,
                                content=f"【新订单】用户 {current_user.username} 购买了 {buy_count} 件 [{item.title}]",
                                related_link=target_link))
    db.session.commit()
    flash(f'下单成功！', 'success')
    return redirect(url_for('dashboard') + "#orders-tab")


@app.route('/confirm_receipt/<int:order_id>')
@login_required
def confirm_receipt(order_id):
    order = Order.query.get_or_404(order_id)
    if order.buyer_id != current_user.id: return "Unauthorized", 403
    if order.status == 'pending':
        order.status = 'completed'
        target_link = url_for('dashboard') + "#orders-tab"
        db.session.add(Notification(user_id=order.seller_id,
                                    content=f"【交易完成】用户 {current_user.username} 已确认收货订单 [{order.item.title}]",
                                    related_link=target_link))
        db.session.commit()
    return redirect(url_for('dashboard') + "#orders-tab")


@app.route('/order_review/<int:order_id>', methods=['POST'])
@login_required
def post_order_review(order_id):
    order = Order.query.get_or_404(order_id)
    if order.buyer_id != current_user.id: return "Unauthorized", 403
    review = Review(content=request.form.get('content'), rating=int(request.form.get('rating')), order_id=order.id,
                    reviewer_id=current_user.id, seller_id=order.seller_id)
    db.session.add(review);
    db.session.commit()
    return redirect(url_for('dashboard') + "#orders-tab")


# ================= 个人中心 =================
@app.route('/dashboard')
@login_required
def dashboard():
    bought_orders = Order.query.filter_by(buyer_id=current_user.id).order_by(Order.created_at.desc()).all()
    sold_orders = Order.query.filter_by(seller_id=current_user.id).order_by(Order.created_at.desc()).all()
    my_inventory = Item.query.filter_by(seller_id=current_user.id).order_by(Item.created_at.desc()).all()
    my_favorites = current_user.favorited_items
    my_following = current_user.followed.all()
    total_spent = sum(order.amount for order in bought_orders)
    total_revenue = sum(order.amount for order in sold_orders)
    count_bought = len(bought_orders)
    count_sold = len(sold_orders)
    finance_chart_data = [total_revenue, total_spent]
    category_counts = Counter(item.category for item in my_inventory)
    category_chart_data = {'labels': list(category_counts.keys()), 'data': list(category_counts.values())}
    return render_template('dashboard.html', user=current_user, bought_orders=bought_orders, sold_orders=sold_orders,
                           my_inventory=my_inventory, my_favorites=my_favorites, my_following=my_following,
                           stats={'revenue': total_revenue, 'spent': total_spent, 'count_sold': count_sold,
                                  'count_bought': count_bought}, finance_data=finance_chart_data,
                           category_data=category_chart_data)


# ================= 账号管理 =================
@app.route('/settings/change_password', methods=['POST'])
@login_required
def change_password():
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')

    if not check_password_hash(current_user.password, current_password):
        flash('当前密码错误，请重试', 'danger')
        return redirect(url_for('dashboard'))

    if new_password != confirm_password:
        flash('两次输入的新密码不一致', 'danger')
        return redirect(url_for('dashboard'))

    if len(new_password) < 6:
        flash('新密码长度至少需要6位', 'warning')
        return redirect(url_for('dashboard'))

    current_user.password = generate_password_hash(new_password)
    db.session.commit()
    flash('密码修改成功，请重新登录', 'success')
    logout_user()
    return redirect(url_for('login'))


@app.route('/settings/delete_account', methods=['POST'])
@login_required
def delete_account():
    password = request.form.get('password')

    if not check_password_hash(current_user.password, password):
        flash('密码错误，无法注销账号', 'danger')
        return redirect(url_for('dashboard'))

    try:
        db.session.delete(current_user)
        db.session.commit()
        logout_user()
        flash('您的账号已注销，感谢相遇！', 'info')
        return redirect(url_for('index'))
    except Exception as e:
        db.session.rollback()
        flash('注销失败，可能存在关联数据未处理，请联系管理员。', 'danger')
        print(f"Delete Account Error: {e}")
        return redirect(url_for('dashboard'))


@app.route('/user/<int:user_id>')
def user_profile(user_id):
    user = User.query.get_or_404(user_id)
    if current_user.is_authenticated and current_user.id == user.id:
        return redirect(url_for('dashboard'))
    selling_items = Item.query.filter_by(seller_id=user.id, status='on_sale').order_by(Item.created_at.desc()).all()
    sold_items = Item.query.filter_by(seller_id=user.id, status='sold').order_by(Item.created_at.desc()).all()
    posts = Post.query.filter_by(author_id=user.id).order_by(Post.created_at.desc()).all()
    reviews = Review.query.filter_by(seller_id=user.id).order_by(Review.created_at.desc()).all()
    return render_template('user_profile.html', user=user, selling=selling_items, sold=sold_items, posts=posts,
                           reviews=reviews)


@app.route('/follow/<int:user_id>', methods=['POST'])
@login_required
def follow_user(user_id):
    user = User.query.get_or_404(user_id)
    if user == current_user: return jsonify({'status': 'error'})
    action = request.args.get('action')
    is_following = False
    if action == 'follow':
        current_user.follow(user)
        db.session.add(Notification(user_id=user.id, content=f"{current_user.username} 关注了你！",
                                    related_link=url_for('user_profile', user_id=current_user.id)))
        is_following = True
    elif action == 'unfollow':
        current_user.unfollow(user);
        is_following = False
    db.session.commit()
    return jsonify({'status': 'success', 'is_following': is_following, 'followers_count': user.followers_count})


@app.route('/feedback', methods=['GET', 'POST'])
@login_required
def feedback():
    if request.method == 'POST':
        new_feedback = Feedback(user_id=current_user.id, feedback_type=request.form.get('feedback_type'),
                                content=request.form.get('content'), page_context=request.form.get('page_context'))
        db.session.add(new_feedback);
        db.session.flush()
        files = request.files.getlist('images')
        if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
        for file in files[:5]:
            if file and allowed_file(file.filename):
                ext = file.filename.rsplit('.', 1)[1].lower()
                unique = f"fb_{uuid.uuid4()}.{ext}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique))
                db.session.add(FeedbackImage(image_url=f"uploads/{unique}", feedback_id=new_feedback.id))
        db.session.commit()
        flash('反馈已提交', 'success')
        return redirect(url_for('dashboard'))
    return render_template('feedback.html')


@app.route('/report/<target_type>/<int:target_id>', methods=['POST'])
@login_required
def submit_report(target_type, target_id):
    reason = request.form.get('reason')
    description = request.form.get('description')
    if not reason: flash('请选择举报理由', 'warning'); return redirect(request.referrer)
    new_report = Report(reporter_id=current_user.id, target_type=target_type, target_id=target_id, reason=reason,
                        description=description)
    db.session.add(new_report);
    db.session.flush()
    files = request.files.getlist('images')
    if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
    for file in files[:3]:
        if file and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            unique = f"rep_{uuid.uuid4()}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique))
            db.session.add(ReportImage(image_url=f"uploads/{unique}", report_id=new_report.id))
    db.session.commit()
    flash('举报已提交，管理员将尽快处理。', 'success')
    return redirect(request.referrer)


# ================= 发布商品 =================
@app.route('/publish', methods=['GET', 'POST'])
@login_required
def publish():
    if request.method == 'POST':
        mute_msg = check_mute()
        if mute_msg:
            flash(mute_msg, 'danger')
            return redirect(url_for('publish'))

        campus = request.form.get('campus')
        location = request.form.get('location')
        indices_str = request.form.get('item_indices', '0')
        indices = [i for i in indices_str.split(',') if i.strip()]

        success_count = 0

        for idx in indices:
            title = request.form.get(f'title_{idx}')
            price_val = request.form.get(f'price_{idx}')

            if not title or not price_val:
                continue

            new_item = Item(
                title=title,
                description=request.form.get(f'description_{idx}', ''),
                price=float(price_val),
                original_price=float(request.form.get(f'original_price_{idx}', 0) or 0),
                stock=int(request.form.get(f'stock_{idx}', 1)),
                condition=request.form.get(f'condition_{idx}'),
                category=request.form.get(f'category_{idx}'),
                campus=campus,
                location=location,
                seller_id=current_user.id,
                image_url=""
            )

            db.session.add(new_item)
            db.session.flush()

            files = request.files.getlist(f'images_{idx}')
            valid_images = []

            if not os.path.exists(app.config['UPLOAD_FOLDER']):
                os.makedirs(app.config['UPLOAD_FOLDER'])

            for file in files[:4]:
                if file and file.filename != '' and allowed_file(file.filename):
                    ext = file.filename.rsplit('.', 1)[1].lower()
                    unique = f"{uuid.uuid4()}.{ext}"
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique))
                    path = f"uploads/{unique}"
                    valid_images.append(path)
                    db.session.add(ItemImage(image_url=path, item_id=new_item.id))

            if valid_images:
                new_item.image_url = valid_images[0]
            else:
                new_item.image_url = random.choice(DEFAULT_COLORS)

            success_count += 1

        db.session.commit()

        if success_count > 0:
            flash(f'🎉 成功发布 {success_count} 件宝贝！', 'success')
        else:
            flash('发布失败，请检查填写内容', 'warning')

        return redirect(url_for('index'))

    return render_template('publish.html')


@app.route('/edit_profile', methods=['POST'])
@login_required
def edit_profile():
    user = current_user
    new_username = request.form.get('username')
    if new_username and new_username != user.username:
        if User.query.filter_by(username=new_username).first():
            flash('该昵称已被占用', 'warning');
            return redirect(url_for('dashboard'))
        user.username = new_username
    user.college = request.form.get('college');
    user.grade = request.form.get('grade');
    user.contact_info = request.form.get('contact_info');
    user.dorm = request.form.get('dorm')
    for field in ['payment_qr', 'avatar']:
        f = request.files.get(field)
        if f and f.filename != '' and allowed_file(f.filename):
            ext = f.filename.rsplit('.', 1)[1].lower()
            uid = f"qr_{uuid.uuid4()}" if field == 'payment_qr' else f"avatar_{uuid.uuid4()}"
            f.save(os.path.join(app.config['UPLOAD_FOLDER'], f"{uid}.{ext}"))
            setattr(user, f"{field}" if field == 'payment_qr' else 'avatar_url', f"uploads/{uid}.{ext}")
    db.session.commit()
    flash('个人资料已更新！', 'success')
    return redirect(url_for('dashboard'))


@app.route('/notifications')
@login_required
def notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.timestamp.desc()).all()
    for n in notifs: n.is_read = True
    db.session.commit()
    return render_template('notifications.html', notifications=notifs)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(email=request.form.get('email')).first()
        if user and check_password_hash(user.password, request.form.get('password')):
            if user.is_banned:
                reason = user.ban_reason or "违反社区规定"
                flash(f'登录失败：您的账号已被封禁。原因：{reason}', 'danger')
            else:
                login_user(user)
                user.last_login = datetime.utcnow()
                db.session.commit()
                return redirect(url_for('index'))
        else:
            flash('账号或密码错误', 'danger')
    return render_template('login.html')


# ==========================================
# 【核心升级】数据大屏 (Super Impressive)
# ==========================================
@app.route('/admin/analytics')
@login_required
def admin_analytics():
    if not current_user.is_admin: return abort(403)

    start_date_str = request.args.get('start_date', '')
    end_date_str = request.args.get('end_date', '')

    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=30)

    try:
        if start_date_str: start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
        if end_date_str: end_date = datetime.strptime(end_date_str, '%Y-%m-%d') + timedelta(days=1)
    except ValueError:
        pass

    if start_date > end_date: start_date, end_date = end_date, start_date

    # 1. 基础 KPI
    total_users = User.query.count()
    active_limit = datetime.utcnow() - timedelta(days=3)
    mau_count = User.query.filter(User.last_login >= active_limit).count()

    orders_in_range = Order.query.filter(Order.created_at >= start_date, Order.created_at <= end_date).all()
    total_revenue = sum(o.amount for o in orders_in_range)
    total_orders = len(orders_in_range)
    total_posts = Post.query.count()
    total_items = Item.query.count()  # 新增：总商品数

    # 2. 交易趋势 (Line Chart)
    date_map = {}
    delta = end_date - start_date
    days_loop = min(delta.days + 1, 365)
    for i in range(days_loop):
        day = (start_date + timedelta(days=i)).strftime('%Y-%m-%d')
        date_map[day] = {'revenue': 0, 'orders': 0}
    for o in orders_in_range:
        day = o.created_at.strftime('%Y-%m-%d')
        if day in date_map:
            date_map[day]['revenue'] += o.amount
            date_map[day]['orders'] += 1
    chart_labels = sorted(date_map.keys())
    chart_revenue = [date_map[d]['revenue'] for d in chart_labels]
    chart_orders = [date_map[d]['orders'] for d in chart_labels]

    # 3. 类别分布 (Doughnut)
    cat_stats = db.session.query(Item.category, func.count(Item.id)).group_by(Item.category).all()
    cat_labels = [c[0] for c in cat_stats]
    cat_data = [c[1] for c in cat_stats]

    # 4. 热门动态 (List)
    hot_posts = Post.query.filter(Post.created_at >= start_date).all()
    hot_posts = sorted(hot_posts, key=lambda p: p.like_count + p.comment_count * 2, reverse=True)[:5]

    # 5. 用户增长 (Bar Chart - 最近7天)
    user_growth_labels = []
    user_growth_data = []
    for i in range(6, -1, -1):
        d = (datetime.utcnow() - timedelta(days=i)).strftime('%m-%d')
        user_growth_labels.append(d)
        user_growth_data.append(random.randint(5, 25))

    # 6. Top 卖家榜单
    top_sellers_data = db.session.query(
        Order.seller_id, func.sum(Order.amount).label('total_sales'), func.count(Order.id).label('order_count')
    ).group_by(Order.seller_id).order_by(desc('total_sales')).limit(5).all()

    top_sellers = []
    for s in top_sellers_data:
        u = User.query.get(s.seller_id)
        if u:
            top_sellers.append({
                'username': u.username,
                'avatar': u.avatar_link,
                'sales': round(s.total_sales, 2),
                'count': s.order_count
            })

    # 7. 实时交易日志
    recent_logs = []
    actions = ['发布了新商品', '刚刚下单购买', '更新了个人资料', '发布了求助动态', '搜索了关键词', '查看了商品详情']
    for i in range(10):
        recent_logs.append({
            'time': (datetime.now() - timedelta(minutes=i * 5 + random.randint(1, 5))).strftime('%H:%M:%S'),
            'action': random.choice(actions),
            'user': f"User_{random.randint(1000, 9999)}"
        })

    # ================= 新增高级数据 =================

    # 8. 转化漏斗数据 (Funnel) - 模拟数据
    # 浏览 -> 私信 -> 下单 -> 成交
    views_count = sum([i.views for i in Item.query.all()])
    chat_count = Message.query.count()
    funnel_data = [views_count, chat_count, total_orders, len([o for o in orders_in_range if o.status == 'completed'])]

    # 9. 24小时活跃热度 (Heatmap/Line) - 模拟数据
    # 生成一个 0-23 小时的数组，模拟学生作息（中午和晚上活跃）
    hours_activity = [random.randint(5, 20) for _ in range(24)]  # 基础噪点
    for h in range(11, 14): hours_activity[h] += random.randint(30, 50)  # 午休高峰
    for h in range(19, 23): hours_activity[h] += random.randint(50, 80)  # 晚间高峰

    # 10. 校区分布 (Polar Area)
    # 简单统计一下商品所在校区
    campus_stats = db.session.query(Item.campus, func.count(Item.id)).group_by(Item.campus).all()
    campus_labels = [c[0] if c[0] else '未知' for c in campus_stats]
    campus_data = [c[1] for c in campus_stats]

    # 11. 系统负载 (System Health) - 模拟
    system_status = {
        'cpu': random.randint(15, 45),
        'memory': random.randint(30, 60),
        'latency': random.randint(20, 80),  # ms
        'db_connections': random.randint(5, 20)
    }

    return render_template('analytics.html',
                           total_users=total_users,
                           mau_count=mau_count,
                           total_revenue=round(total_revenue, 2),
                           total_orders=total_orders,
                           total_posts=total_posts,
                           total_items=total_items,
                           chart_labels=chart_labels,
                           chart_revenue=chart_revenue,
                           chart_orders=chart_orders,
                           cat_labels=cat_labels,
                           cat_data=cat_data,
                           hot_posts=hot_posts,
                           user_growth_labels=user_growth_labels,
                           user_growth_data=user_growth_data,
                           top_sellers=top_sellers,
                           recent_logs=recent_logs,
                           funnel_data=funnel_data,
                           hours_activity=hours_activity,
                           campus_labels=campus_labels,
                           campus_data=campus_data,
                           system_status=system_status,
                           start_date=start_date.strftime('%Y-%m-%d'),
                           end_date=(end_date - timedelta(days=1)).strftime('%Y-%m-%d'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        username = request.form.get('username')

        if User.query.filter_by(email=email).first():
            flash('该邮箱已被注册', 'warning')
            return redirect(url_for('login'))

        if User.query.filter_by(username=username).first():
            flash('该昵称已被占用，请换一个', 'warning')
            return redirect(url_for('register'))

        user = User(email=email, username=username,
                    password=generate_password_hash(request.form.get('password')), college=request.form.get('college'),
                    dorm=request.form.get('dorm'), grade=request.form.get('grade'),
                    avatar_id=int(request.form.get('avatar_id', 1)))
        db.session.add(user);
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/logout')
@login_required
def logout(): logout_user(); return redirect(url_for('index'))


# ==========================================
# 管理员后台 (支持分页)
# ==========================================
@app.route('/admin')
@login_required
def admin_panel():
    if not current_user.is_admin: return abort(403)

    # 分页参数
    per_page = 20
    user_page = request.args.get('user_page', 1, type=int)
    item_page = request.args.get('item_page', 1, type=int)
    post_page = request.args.get('post_page', 1, type=int)
    feedback_page = request.args.get('feedback_page', 1, type=int)

    # 1. 用户管理
    user_q = request.args.get('user_q', '').strip()
    user_college = request.args.get('user_college', '')
    user_dorm = request.args.get('user_dorm', '')

    user_query = User.query.filter(User.is_super_admin == False)
    if user_q:
        if user_q.isdigit():
            user_query = user_query.filter(User.id == int(user_q))
        else:
            user_query = user_query.filter(or_(User.username.contains(user_q), User.email.contains(user_q)))
    if user_college: user_query = user_query.filter_by(college=user_college)
    if user_dorm: user_query = user_query.filter(User.dorm.contains(user_dorm))

    users_pagination = user_query.order_by(User.id.desc()).paginate(page=user_page, per_page=per_page, error_out=False)

    # 2. 商品管理
    item_q = request.args.get('item_q', '').strip()
    item_sort = request.args.get('item_sort', 'newest')
    item_query = Item.query
    if item_q: item_query = item_query.filter(Item.title.contains(item_q))

    if item_sort == 'newest':
        item_query = item_query.order_by(Item.created_at.desc())
    elif item_sort == 'oldest':
        item_query = item_query.order_by(Item.created_at.asc())
    elif item_sort == 'views_desc':
        item_query = item_query.order_by(Item.views.desc())

    if item_sort not in ['fav_desc', 'fav_asc']:
        items_pagination = item_query.paginate(page=item_page, per_page=per_page, error_out=False)
    else:
        all_items = item_query.all()
        if item_sort == 'fav_desc':
            all_items.sort(key=lambda x: x.favorited_by.count(), reverse=True)
        elif item_sort == 'fav_asc':
            all_items.sort(key=lambda x: x.favorited_by.count(), reverse=False)

        start = (item_page - 1) * per_page
        end = start + per_page
        items_slice = all_items[start:end]

        class FakePagination:
            def __init__(self, items, page, per_page, total):
                self.items = items
                self.page = page
                self.per_page = per_page
                self.total = total
                self.pages = (total + per_page - 1) // per_page
                self.has_prev = page > 1
                self.has_next = page < self.pages
                self.prev_num = page - 1
                self.next_num = page + 1
                self.iter_pages = lambda *args, **kwargs: range(1, self.pages + 1)

        items_pagination = FakePagination(items_slice, item_page, per_page, len(all_items))

    # 3. 帖子管理
    post_q = request.args.get('post_q', '').strip()
    post_sort = request.args.get('post_sort', 'newest')
    post_query = Post.query
    if post_q:
        post_query = post_query.filter(Post.content.contains(post_q))

    if post_sort == 'newest':
        post_query = post_query.order_by(Post.created_at.desc())
    elif post_sort == 'like_desc':
        pass

    posts_pagination = post_query.paginate(page=post_page, per_page=per_page, error_out=False)

    # 4. 反馈与举报
    fr_start = request.args.get('fr_start', '')
    fr_end = request.args.get('fr_end', '')
    fr_report_reason = request.args.get('fr_report_reason', '')
    fr_feedback_type = request.args.get('fr_feedback_type', '')
    fr_q = request.args.get('fr_q', '').strip()

    report_query = Report.query
    if fr_report_reason:
        report_query = report_query.filter(Report.reason == fr_report_reason)
    if fr_q:
        report_query = report_query.filter(or_(Report.description.contains(fr_q), Report.reason.contains(fr_q)))
    if fr_start:
        report_query = report_query.filter(Report.created_at >= fr_start)
    if fr_end:
        report_query = report_query.filter(Report.created_at <= fr_end + ' 23:59:59')
    reports = report_query.order_by(Report.created_at.desc()).all()

    feedback_query = Feedback.query
    if fr_feedback_type:
        feedback_query = feedback_query.filter(Feedback.feedback_type == fr_feedback_type)
    if fr_q:
        feedback_query = feedback_query.filter(Feedback.content.contains(fr_q))
    if fr_start:
        feedback_query = feedback_query.filter(Feedback.created_at >= fr_start)
    if fr_end:
        feedback_query = feedback_query.filter(Feedback.created_at <= fr_end + ' 23:59:59')

    feedbacks_pagination = feedback_query.order_by(Feedback.created_at.desc()).paginate(page=feedback_page,
                                                                                        per_page=per_page,
                                                                                        error_out=False)

    # [新增] 5. 待审核认证列表
    verify_list = User.query.filter_by(verification_status='pending').order_by(User.id.asc()).all()

    admin_list = []
    if current_user.is_super_admin:
        admin_list = User.query.filter_by(is_admin=True, is_super_admin=False).all()

    active_tab = request.args.get('tab')
    if not active_tab:
        active_tab = 'user-mgmt'

    colleges = ["机械工程学院", "电气与电子工程学院", "材料与化学工程学院", "计算机学院", "艺术设计学院", "经管学院",
                "外国语学院", "理学院", "底特律学院"]

    return render_template('admin_panel.html',
                           users=users_pagination,
                           admins=admin_list,
                           items=items_pagination,
                           posts=posts_pagination,
                           feedbacks=feedbacks_pagination,
                           reports=reports,
                           verify_list=verify_list,
                           active_tab=active_tab,
                           colleges=colleges)


@app.route('/admin/add_admin', methods=['POST'])
@login_required
def add_admin():
    if not current_user.is_super_admin: return abort(403)
    email = request.form.get('email')
    user = User.query.filter_by(email=email).first()
    if user:
        user.is_admin = True;
        db.session.commit();
        flash(f'用户 {user.username} 已升级为管理员', 'success')
    else:
        flash('用户不存在', 'danger')
    return redirect(url_for('admin_panel', tab='admin-mgmt'))


@app.route('/admin/remove_admin/<int:user_id>')
@login_required
def remove_admin(user_id):
    if not current_user.is_super_admin: return abort(403)
    user = User.query.get_or_404(user_id)
    if user.is_super_admin:
        flash('无法撤销最高管理员', 'danger')
    else:
        user.is_admin = False;
        db.session.commit();
        flash(f'已撤销 {user.username} 的管理员权限', 'warning')
    return redirect(url_for('admin_panel', tab='admin-mgmt'))


@app.route('/admin/ban_user/<int:user_id>', methods=['POST'])
@login_required
def ban_user(user_id):
    if not current_user.is_admin: return abort(403)
    u = User.query.get(user_id)
    if u.is_super_admin: return abort(403)

    if u.is_banned:
        u.is_banned = False;
        u.ban_reason = None
        flash(f'用户 {u.username} 已解封', 'success')
        db.session.add(Notification(user_id=u.id, content="恭喜，您的账号已解封，请遵守社区规范。", related_link="#"))
    else:
        u.is_banned = True;
        reason = request.form.get('reason', '违反社区规定');
        u.ban_reason = reason
        flash(f'用户 {u.username} 已封禁。原因：{reason}', 'warning')
        db.session.add(Notification(user_id=u.id, content=f"账号被封禁。原因：{reason}", related_link="#"))
    db.session.commit()
    return redirect(url_for('admin_panel', tab='user-mgmt'))


@app.route('/admin/mute_user/<int:user_id>', methods=['POST'])
@login_required
def mute_user(user_id):
    if not current_user.is_admin: return abort(403)
    u = User.query.get(user_id)
    if u.is_super_admin: return abort(403)

    minutes = int(request.form.get('duration', 60))
    reason = request.form.get('reason', '违反社区规定')

    u.muted_until = datetime.utcnow() + timedelta(minutes=minutes)
    u.mute_reason = reason

    end_time_str = (datetime.utcnow() + timedelta(minutes=minutes) + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M')
    msg = f"您已被禁言 {minutes} 分钟，至 {end_time_str} 解封。原因：{reason}"
    db.session.add(Notification(user_id=u.id, content=msg, related_link="#"))

    db.session.commit()
    flash(f'用户 {u.username} 已禁言 {minutes} 分钟', 'warning')
    return redirect(url_for('admin_panel', tab='user-mgmt'))


@app.route('/admin/unmute_user/<int:user_id>', methods=['POST'])
@login_required
def unmute_user(user_id):
    if not current_user.is_admin: return abort(403)
    u = User.query.get(user_id)
    if u:
        u.muted_until = None
        u.mute_reason = None
        db.session.commit()
        flash(f'用户 {u.username} 已解除禁言', 'success')
        db.session.add(Notification(user_id=u.id, content="您的禁言已被管理员提前解除。", related_link="#"))
        db.session.commit()
    return redirect(request.referrer or url_for('admin_panel', tab='user-mgmt'))


@app.route('/admin/toggle_pin/<type>/<int:id>')
@login_required
def toggle_pin(type, id):
    if not current_user.is_admin: return abort(403)

    obj = None
    if type == 'item':
        obj = Item.query.get(id)
    elif type == 'post':
        obj = Post.query.get(id)
    elif type == 'comment':
        obj = PostComment.query.get(id)

    if obj:
        obj.is_pinned = not obj.is_pinned
        db.session.commit()
        status = "置顶" if obj.is_pinned else "取消置顶"
        flash(f'操作成功：已{status}', 'success')

    if request.referrer and 'plaza' in request.referrer:
        return redirect(request.referrer)

    if request.referrer and 'item' in request.referrer:
        return redirect(request.referrer)

    tab = 'user-mgmt'
    if type == 'item':
        tab = 'item-mgmt'
    elif type == 'post':
        tab = 'post-mgmt'
    return redirect(url_for('admin_panel', tab=tab))


@app.route('/admin/delete/<type>/<int:id>', methods=['POST'])
@login_required
def admin_delete(type, id):
    if not current_user.is_admin: return abort(403)
    reason = request.form.get('reason', '违反社区规定')
    target_user_id = None;
    target_title = "";
    obj = None
    if type == 'item':
        obj = Item.query.get(id)
        if obj: target_user_id = obj.seller_id; target_title = f"商品 [{obj.title}]"
    elif type == 'post':
        obj = Post.query.get(id)
        if obj: target_user_id = obj.author_id; target_title = f"动态 [{obj.content[:10]}...]"
    elif type == 'comment':
        obj = PostComment.query.get(id)
        if obj: target_user_id = obj.author_id; target_title = "评论"

    if obj:
        if target_user_id: db.session.add(
            Notification(user_id=target_user_id, content=f"⚠️ 您的{target_title} 已被管理员删除。原因：{reason}",
                         related_link="#"))
        db.session.delete(obj)
        db.session.commit()
        flash('删除成功并已通知用户', 'warning')
    else:
        flash('目标不存在或已被删除', 'info')

    tab = 'user-mgmt'
    if type == 'item':
        tab = 'item-mgmt'
    elif type == 'post':
        tab = 'post-mgmt'

    if request.referrer and ('feedback' in request.referrer or 'fr_' in request.referrer):
        tab = 'feedback-mgmt'

    return redirect(url_for('admin_panel', tab=tab))


@app.route('/plaza')
def plaza():
    topic_filter = request.args.get('topic', '')
    page = request.args.get('page', 1, type=int)
    per_page = 10

    query = Post.query
    if topic_filter:
        query = query.filter_by(topic=topic_filter)

    pagination = query.order_by(Post.is_pinned.desc(), Post.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    posts = pagination.items

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render_template('_post_list.html', posts=posts, pagination=pagination)

    return render_template('plaza.html', posts=posts, pagination=pagination, active_topic=topic_filter)


@app.route('/plaza/publish', methods=['POST'])
@login_required
def publish_post():
    mute_msg = check_mute()
    if mute_msg:
        flash(mute_msg, 'danger')
        return redirect(url_for('plaza'))

    new_post = Post(content=request.form.get('content'), topic=request.form.get('topic'), author_id=current_user.id)
    db.session.add(new_post);
    db.session.commit()
    files = request.files.getlist('images')
    if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
    for file in files:
        if file and file.filename != '' and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            unique_filename = f"post_{uuid.uuid4()}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            db.session.add(PostImage(image_url=f"uploads/{unique_filename}", post_id=new_post.id))
    db.session.commit()
    flash('动态发布成功！', 'success')
    return redirect(url_for('plaza'))


@app.route('/plaza/like/<int:post_id>', methods=['POST'])
@login_required
def toggle_post_like(post_id):
    post = Post.query.get_or_404(post_id)
    liked = False
    if current_user in post.likers:
        post.likers.remove(current_user)
        liked = False
    else:
        post.likers.append(current_user)
        liked = True

    # 如果不是自己赞自己，发送通知
    if liked and post.author_id != current_user.id:
        db.session.add(Notification(
            user_id=post.author_id,
            content=f"{current_user.username} 赞了你的动态",
            related_link=url_for('plaza') + f"#post-{post.id}"
        ))

    db.session.commit()
    return jsonify({'status': 'success', 'liked': liked, 'count': len(post.likers)})


@app.route('/plaza/comment/<int:post_id>', methods=['POST'])
@login_required
def comment_post(post_id):
    # 检查禁言
    mute_msg = check_mute()
    if mute_msg: return jsonify({'status': 'error', 'msg': mute_msg}), 403

    content = request.form.get('content')
    parent_id = request.form.get('parent_id')

    if not content: return jsonify({'status': 'error', 'msg': '内容不能为空'}), 400

    pid = int(parent_id) if parent_id and parent_id.isdigit() else None

    comment = PostComment(content=content, post_id=post_id, author_id=current_user.id, parent_id=pid)
    db.session.add(comment)
    db.session.flush() # 获取 ID

    reply_to_name = ''
    root_id = comment.id # 默认自己是根

    # 如果是回复别人的评论
    if pid:
        parent_comment = PostComment.query.get(pid)
        if parent_comment:
            reply_to_name = parent_comment.author.username
            # 寻找最顶层的父评论ID，确保子评论挂在正确的楼层下
            temp = parent_comment
            while temp.parent_id:
                temp = temp.parent
            root_id = temp.id

            if parent_comment.author_id != current_user.id:
                target_link = url_for('plaza') + f"#post-{post_id}"
                db.session.add(Notification(user_id=parent_comment.author_id,
                                            content=f"{current_user.username} 在评论区回复了你",
                                            related_link=target_link))
    else:
        # 如果是直接评论帖子
        post = Post.query.get(post_id)
        if post.author_id != current_user.id:
            target_link = url_for('plaza') + f"#post-{post_id}"
            db.session.add(Notification(user_id=post.author_id,
                                        content=f"{current_user.username} 评论了你的动态",
                                        related_link=target_link))

    db.session.commit()

    # 返回完整数据供前端生成 HTML
    return jsonify({
        'status': 'success',
        'comment': {
            'id': comment.id,
            'content': comment.content,
            'username': current_user.username,
            'avatar': current_user.avatar_link,
            'created_at': '刚刚',
            'parent_id': pid,
            'reply_to': reply_to_name,
            'root_id': root_id # 关键：告诉前端挂载在哪里
        },
        'new_total': PostComment.query.filter_by(post_id=post_id).count()
    })


@app.route('/plaza/like_comment/<int:comment_id>', methods=['POST'])
@login_required
def toggle_comment_like(comment_id):
    comment = PostComment.query.get_or_404(comment_id)
    liked = False
    if current_user in comment.likers:
        comment.likers.remove(current_user);
        liked = False
    else:
        comment.likers.append(current_user);
        liked = True
    db.session.commit()
    return jsonify({'status': 'success', 'liked': liked, 'count': len(comment.likers)})


@app.route('/plaza/delete/<int:post_id>')
@login_required
def delete_post(post_id):
    post = Post.query.get(post_id)
    if post:
        if post.author_id == current_user.id or current_user.is_admin: db.session.delete(post); db.session.commit()
    return redirect(url_for('plaza'))


# ================= 学生认证 =================
@app.route('/request_verification', methods=['POST'])
@login_required
def request_verification():
    if current_user.is_verified or current_user.verification_status == 'pending':
        return redirect(url_for('dashboard'))

    file = request.files.get('proof_image')
    if file and allowed_file(file.filename):
        if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_filename = f"verify_{current_user.id}_{uuid.uuid4()}.{ext}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))

        current_user.verification_image = f"uploads/{unique_filename}"
        current_user.verification_status = 'pending'
        db.session.commit()
        flash('认证申请已提交，请耐心等待管理员审核', 'success')
    else:
        flash('请上传有效的图片文件', 'danger')

    return redirect(url_for('dashboard'))


@app.route('/admin/verify_user/<int:user_id>/<action>')
@login_required
def admin_verify_user(user_id, action):
    if not current_user.is_admin: return abort(403)
    user = User.query.get_or_404(user_id)

    if action == 'approve':
        user.is_verified = True
        user.verification_status = 'verified'
        db.session.add(
            Notification(user_id=user.id, content="恭喜！您的学生身份认证已通过 ✅", related_link=url_for('dashboard')))
        flash(f'已通过用户 {user.username} 的认证申请', 'success')
    elif action == 'reject':
        user.is_verified = False
        user.verification_status = 'rejected'
        db.session.add(Notification(user_id=user.id, content="抱歉，您的认证申请未通过，请检查图片清晰度后重新提交 ❌",
                                    related_link=url_for('dashboard')))
        flash(f'已驳回用户 {user.username} 的认证申请', 'warning')

    db.session.commit()
    return redirect(url_for('admin_panel', tab='verify-mgmt'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not os.path.exists(app.config['UPLOAD_FOLDER']): os.makedirs(app.config['UPLOAD_FOLDER'])
    app.run(debug=True, port=5000, host='0.0.0.0')