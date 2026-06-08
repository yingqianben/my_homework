from django.shortcuts import render, redirect
from django.http import HttpResponse, JsonResponse
from .models import *
from myapp.utils.llm_client import call_aliyun_llm
import json
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

def ai_chat_view(request):
    """
    显示 AI 对话页面并处理 AJAX 请求
    """
    if request.method == "POST":
        user_input = request.POST.get("user_input", "").strip()
        if not user_input:
            return JsonResponse({"error": "输入不能为空"}, status=400)
        
        # 获取所有菜品信息
        foods = Food.objects.all()
        
        # 构建菜品信息文本（可根据需要调整字段）
        foods_info = "【以下是当前平台菜品清单】\n"
        for idx, food in enumerate(foods, 1):
            # 展示关键字段：名称、价格、简介（可自行增删）
            foods_info += f"{idx}. {food.name} | 价格: ¥{food.price} | 简介: {food.inf}\n"
            # 可选：如果希望包含评分和售出份数，可以取消注释下面一行
            foods_info += f"| 评分: {food.rating if food.ratenum > 0 else '暂无'} | 售出: {food.sale}份 | 下单人数: {food.saleperson}人\n"
        
        # 构建完整的系统提示（包含动态菜品信息）
        system_prompt = f"""你是这个平台的美食助手，擅长回答关于菜品、烹饪、饮食文化的问题。
        {foods_info}
        你可以根据用户的提问，从这份菜品清单中推荐相关菜品，或者解答用户关于烹饪和饮食文化的疑问。
        请尽量提供详细且有用的回答，帮助用户更好地了解和选择菜品。"""
        
        reply = call_aliyun_llm(user_input, system_prompt=system_prompt)

        if reply is None:
            return JsonResponse({"error": "AI 服务暂时不可用，请稍后重试"}, status=500)
        return JsonResponse({"reply": reply})

    # GET 请求返回页面
    return render(request, "ai_chat.html")

from django.db.models import Sum, Max, Avg, Q

def get_login_user(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return None
    return User.objects.filter(id=user_id).first()


def is_merchant(user):
    return user is not None and user.usertype == 2

def is_rider(user):
    return user is not None and user.usertype == 1

def update_food_rating(food):
    """重新计算并更新食物的评分和评分人数"""
    from django.db.models import Avg, Count
    stats = Order.objects.filter(food=food, pos=5, scoretofood__gt=0).aggregate(
        avg_score=Avg('scoretofood'),
        count=Count('id'),
    )
    count = stats['count'] or 0
    if count == 0:
        food.rating = 0.0
        food.ratenum = 0
    else:
        food.rating = round(float(stats['avg_score']), 1)
        food.ratenum = count
    food.save()

def index(request):
    return render(request, 'index.html')

def login(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        usertype = request.POST.get('usertype')
        if not u or not p:
            return HttpResponse("请填写用户名和密码！")
        if usertype not in ('0', '1', '2'):
            return HttpResponse("请选择身份！")
        
        # 后端密码校验：8-16位字符，必须包含字母和数字
        import re
        if not re.match(r'^(?=.*[a-zA-Z])(?=.*\d).{8,16}$', p):
            return HttpResponse("密码不符合要求：必须在8-16位之间，且必须同时包含英文字母和数字！")
        
        usertype = int(usertype)
        user = User.objects.filter(username=u).first()
        if not user:
            # 新用户，同步录入数据库
            user = User.objects.create(username=u, password=p, usertype=usertype)
            request.session['user_id'] = user.id
            if usertype == 1:
                return redirect('/rider/')
            return redirect('/food/')
        else:
            # 老用户，检索密码和身份
            if user.password != p:
                return HttpResponse('<script>alert("用户名或者密码错误");history.back();</script>')
            if user.usertype != usertype:
                return HttpResponse('<script>alert("登录失败，用户的身份选择错误");history.back();</script>')
            request.session['user_id'] = user.id
            if usertype == 1:
                return redirect('/rider/')
            return redirect('/food/')
    return render(request, 'login.html')

def food(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
    user = User.objects.filter(id=user_id).first()
    foods = Food.objects.all()
    return render(request, 'food/food.html', {
        'foods': foods,
        'user_id': user_id,
        'is_merchant': is_merchant(user),
    })

def foodsend(request):
    user = get_login_user(request)
    if not user:
        return redirect('/index/')
    if not is_merchant(user):
        return HttpResponse("只有商家可以添加美食！")

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        price = request.POST.get('price', '').strip()
        image = request.POST.get('image', '').strip()
        providor = request.POST.get('providor', '').strip()
        inf = request.POST.get('inf', '').strip()

        if not name or not price or not image or not providor:
            return HttpResponse("请填写完整的美食信息！")

        try:
            price = float(price)
        except ValueError:
            return HttpResponse("价格必须是数字！")

        Food.objects.create(
            name=name,
            price=price,
            image=image,
            providor=providor,
            inf=inf,
            merchant=user,
        )
        return redirect('/food/')

    return render(request, 'food/foodsend.html', {'user_id': user.id})

def space(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')

    user = User.objects.get(id=user_id)

    if request.method == 'POST':
        phone = request.POST.get('phone', '')
        word = request.POST.get('word', '')
        user.phone = phone
        user.word = word
        user.save()
        return redirect('/space/')

    context = {
        'user': user,
        'is_merchant': is_merchant(user),
        'is_rider': is_rider(user),
    }

    if is_rider(user):
        # 骑手：已接订单(pos=1,2,4) 和 已完成订单(pos=5)
        context['rider_active_orders'] = Order.objects.filter(
            rider=user, pos__in=[1, 2, 4]
        ).select_related('food', 'user').order_by('-time')
        context['rider_done_orders'] = Order.objects.filter(
            rider=user, pos=5
        ).select_related('food', 'user').order_by('-time')
        return render(request, 'space.html', context)

    if is_merchant(user):
        merchant_foods = []
        for food in Food.objects.filter(merchant=user):
            orders = Order.objects.filter(food=food)
            agg = orders.aggregate(
                total_num=Sum('num'),
                total_cost=Sum('cost'),
                latest_time=Max('time'),
                avg_score=Avg('scoretofood', filter=Q(scoretofood__gt=0)),
            )
            latest_order = orders.order_by('-time').first()
            merchant_foods.append({
                'food': food,
                'total_num': agg['total_num'] or 0,
                'total_cost': agg['total_cost'] or 0,
                'address': latest_order.address if latest_order else food.providor,
                'latest_time': agg['latest_time'],
                'avg_score': agg['avg_score'],
            })
        context['merchant_foods'] = merchant_foods
        context['merchant_hotels'] = Hotel.objects.filter(merchant=user)
        context['merchant_plays'] = Play.objects.filter(merchant=user)
        # 商家：当前订单(pos=1，骑手已接单待出餐) 和 已完成订单(pos=2,4,5)
        context['merchant_current_orders'] = Order.objects.filter(
            food__merchant=user, pos=1
        ).select_related('food', 'user', 'rider').order_by('-time')
        context['merchant_done_orders'] = Order.objects.filter(
            food__merchant=user, pos__in=[2, 4, 5]
        ).select_related('food', 'user', 'rider').order_by('-time')
    else:
        context['orders'] = Order.objects.filter(user=user)
        context['hotel_orders'] = HotelOrder.objects.filter(user=user)
        context['play_orders'] = PlayOrder.objects.filter(user=user)
        context['blogs'] = Blog.objects.filter(authorid=user, isdeleted=False)

    return render(request, 'space.html', context)

def fooddetails(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
        
    food_id = request.GET.get('foodid')
    
    if not food_id:
        return HttpResponse("参数错误！")
        
    food = Food.objects.filter(id=food_id).first()
    if not food:
        return HttpResponse("食物不存在！")
        
    # 查询当前用户在此食物上的订单记录
    orders = Order.objects.filter(user_id=user_id, food_id=food_id)
    order_times = orders.count()
    total_copies = orders.aggregate(Sum('num'))['num__sum'] or 0
    records = Order.objects.filter(food_id=food_id)

    context = {
        'food': food,
        'user_id': user_id,
        'order_times': order_times,
        'total_copies': total_copies,
        'records': records
    }
    
    return render(request, 'food/fooddetails.html', context)

def foodorder(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
        
    food_id = request.GET.get('foodid')
    
    if not food_id:
        return HttpResponse("参数错误！")
        
    if request.method == 'POST':
        num = request.POST.get('num')
        address = request.POST.get('address')
        
        if not num or not address:
            return HttpResponse("请填写完整的下单信息！")
            
        Order.objects.create(
            user_id=user_id,
            food_id=food_id,
            num=num,
            address=address,
            cost=Food.objects.get(id=food_id).price * int(num),
            pos=0
        )
        return redirect(f'/fooddetails/?userid={user_id}&foodid={food_id}')
        
    food = Food.objects.get(id=food_id)
    return render(request, 'food/foodorder.html', {'food': food, 'user_id': user_id})

def orderpos(request):
    if not request.session.get('user_id'):
        return redirect('/index/')
        
    order_id = request.GET.get('orderid') 
    if not order_id:
        return HttpResponse("参数错误！")
        
    order = Order.objects.filter(id=order_id).first()
    if not order:
        return HttpResponse("订单不存在！")
    
    return render(request, 'foodorder/orderpos.html', {'orders': order})

def ordercomment(request):
    if not request.session.get('user_id'):
        return redirect('/index/')
        
    order_id = request.GET.get('orderid')
    if not order_id:
        return HttpResponse("参数错误！")
        
    order = Order.objects.filter(id=order_id).first()
    if not order:
        return HttpResponse("订单不存在！")
        
    if request.method == 'POST':
        scoretofood = request.POST.get('scoretofood')
        scoretodeliver = request.POST.get('scoretodeliver')
        comment = request.POST.get('comment', '')
        
        # 基本校验
        try:
            sf = float(scoretofood)
            sd = float(scoretodeliver)
            if not (0.0 < sf <= 5.0) or not (0.0 < sd <= 5.0):
                return HttpResponse("评分必须大于0.0且小于等于5.0的数值！")
        except (TypeError, ValueError):
            return HttpResponse("评分必须是数值！")
            
        if len(comment) > 200:
            return HttpResponse("评论长度不能超过200个字符！")
            
        # 记录评分信息，并且修改 pos 为 5
        order.scoretofood = round(sf, 1)
        order.scoretodeliver = round(sd, 1)
        order.comment = comment
        order.pos = 5
        order.save()

        # 同步更新食物评分
        update_food_rating(order.food)

        return redirect('/space/')
        
    return render(request, 'foodorder/ordercomment.html', {'orders': order})

def blog(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
        
    blogs = Blog.objects.filter(isdeleted=False)
    return render(request, 'blog/blogs.html', {'blogs': blogs,'user_id': user_id})

def blogsend(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
    
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        content = request.POST.get('content', '').strip()
        if not title or not content:
            return HttpResponse("标题和内容不能为空！")
        
        Blog.objects.create(
            title=title,
            content=content,
            authorid_id=user_id
        )
        return redirect('/blog/')
    
    return render(request, 'blog/blogsend.html')

def blogsdetails(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/index/')
        
    blog_id = request.GET.get('blogid')
    if not blog_id:
        return HttpResponse("参数错误！")
        
    blog = Blog.objects.filter(id=blog_id, isdeleted=False).first()
    if not blog:
        return HttpResponse("博客不存在！")
    
    # blog.authorid 已经是 User 对象（如果外键字段名为 authorid）
    author = blog.authorid
    author_name = author.username if author else "未知作者"
    comments = Comment.objects.filter(blogid=blog, isdeleted=False).order_by('-created_at')
    for comment in comments:
        user = User.objects.filter(id=comment.userid).first()
        comment.username = user.username if user else '匿名用户'

    print(f"blog.authorid.id: {blog.authorid.id}")
    print(f"user_id: {user_id}")
    print(type(blog.authorid.id))
    print(type(user_id))
    
    return render(request, 'blog/blogsdetails.html', {'blog': blog, 'user_id': user_id, 'author_name': author_name, 'comments': comments})

@require_http_methods(["POST"])
@ensure_csrf_cookie
def blogcomment(request):
    """
    处理博客评论的 AJAX 请求
    请求体 JSON: {"blog_id": int, "content": str}
    返回 JSON: {"status": "ok"} 或 {"error": "错误信息"}
    """
    user_id = request.session.get('user_id')
    if not user_id:
        return JsonResponse({'error': '未登录，请先登录'}, status=401)
        
    try:
        # 解析 JSON 数据
        data = json.loads(request.body)
        blog_id = data.get('blog_id')
        content = data.get('content', '').strip()
    except json.JSONDecodeError:
        return JsonResponse({'error': '无效的请求数据'}, status=400)

    # 基本验证
    if not blog_id:
        return JsonResponse({'error': '缺少博客ID'}, status=400)
    if not content:
        return JsonResponse({'error': '评论内容不能为空'}, status=400)
    if len(content) > 500:
        return JsonResponse({'error': '评论内容不能超过500字'}, status=400)

    # 获取博客对象
    try:
        blog = Blog.objects.get(id=blog_id)
    except Blog.DoesNotExist:
        return JsonResponse({'error': '博客不存在'}, status=404)

    # 创建评论（假设 BlogComment 模型有 blog, user, content, created_at 字段）
    comment = Comment.objects.create(
        blogid=blog,
        userid=user_id,
        content=content
    )

    # 返回成功响应
    return JsonResponse({
        'status': 'ok',
        'message': '评论发布成功',
        'comment_id': comment.id,
        # 可选：返回评论的部分信息供前端动态追加
        'created_at': comment.created_at.strftime('%Y-%m-%d %H:%M:%S')
    })

@csrf_exempt
def delete_blog(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return JsonResponse({'error': '未登录，请先登录'}, status=401)
        
    if request.method == 'DELETE':
        try:
            uid = user_id
            user = User.objects.filter(id=uid).first()
            blog_id_str = request.GET.get('blogid')
            blog_id = int(blog_id_str) if blog_id_str and blog_id_str.isdigit() else None
            blog = Blog.objects.get(id=blog_id, authorid=user)
            blog.isdeleted = True
            blog.save()
            return JsonResponse({'success': True})
        except Blog.DoesNotExist:
            return JsonResponse({'error': '博客不存在或无删除权限'}, status=404)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)
    return JsonResponse({'error': '请求方式错误'}, status=405)

@csrf_exempt
def delete_comment(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return JsonResponse({'error': '未登录，请先登录'}, status=401)
        
    if request.method == 'DELETE':
        try:
            uid = user_id
            comment_id_str = request.GET.get('commentid')
            comment_id = int(comment_id_str) if comment_id_str and comment_id_str.isdigit() else None
            comment = Comment.objects.get(id=comment_id, userid=uid)
            comment.isdeleted = True
            comment.save()
            return JsonResponse({'success': True})
        except Comment.DoesNotExist:
            return JsonResponse({'error': '评论不存在或无删除权限'}, status=404)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)
    return JsonResponse({'error': '请求方式错误'}, status=405)