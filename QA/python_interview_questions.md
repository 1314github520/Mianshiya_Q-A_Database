Q: 什么是 Python 的 GIL?它对多线程程序有什么影响?
A: GIL(Global Interpreter Lock,全局解释器锁)是 CPython 解释器采用的一种机制,
用于保证同一时刻只有一个线程执行 Python 字节码。

产生原因:
CPython 的内存管理不是线程安全的,引用计数机制在多线程下会出现竞态条件。
为简化实现,CPython 引入 GIL,任意时刻仅允许一个线程执行字节码。

对多线程的影响:
1. CPU 密集型任务:多线程无法利用多核,性能与单线程接近甚至更差(线程切换开销)
2. I/O 密集型任务:多线程仍能提升性能,因为 I/O 阻塞时会释放 GIL,其他线程可执行
3. 无法实现真正的并行计算:多核并行需使用 multiprocessing 或 C 扩展

规避方案:
- 使用 multiprocessing 模块(多进程,每个进程有独立 GIL)
- 使用 C 扩展(numpy/OpenCV 等会在计算时释放 GIL)
- 使用 asyncio 协程(I/O 密集型场景)
- 使用 Jython、IronPython 等无 GIL 的 Python 实现

Q: Python 中的装饰器是什么?如何实现一个带参数的装饰器?
A: 装饰器(Decorator)是一种用于修改函数或类行为的语法糖,本质是一个接收函数作为参数
并返回新函数的高阶函数。装饰器通过 @decorator 语法应用到目标函数上。

基本装饰器示例:
    def log(func):
        def wrapper(*args, **kwargs):
            print(f"调用 {func.__name__}")
            return func(*args, **kwargs)
        return wrapper

    @log
    def hello():
        print("hello")

带参数的装饰器需要再嵌套一层:
    def repeat(times):
        def decorator(func):
            def wrapper(*args, **kwargs):
                for _ in range(times):
                    result = func(*args, **kwargs)
                return result
            return wrapper
        return decorator

    @repeat(3)
    def greet():
        print("hi")

关键点:
1. 使用 functools.wraps 保留原函数的元信息(__name__/__doc__)
2. *args, **kwargs 保证装饰器可适配任意签名的函数
3. 类也可以作为装饰器(实现 __call__ 方法)

Q: 生成器(Generator)和列表(List)有什么区别?生成器的优势是什么?
A: 核心区别:
1. 内存占用:列表一次性生成所有元素并存储在内存;生成器按需生成,每次只产生一个元素
2. 求值时机:列表是立即求值(eager);生成器是惰性求值(lazy)
3. 迭代次数:列表可重复迭代;生成器只能迭代一次(耗尽后需重新创建)
4. 语法:列表用 [] 推导式;生成器用 () 推导式或 yield 关键字

生成器优势:
1. 内存高效:处理大数据集(如读取大文件)时不会一次性加载到内存
2. 无限序列:可表示无限流(如 fibonacci 生成器)
3. 流式处理:管道式数据处理,逐级消费上游产物
4. 提前返回:遇到 break 可提前终止,避免无用计算

示例:
    # 列表:一次性生成 100 万元素,占用大量内存
    nums_list = [x * 2 for x in range(1000000)]

    # 生成器:按需生成,几乎不占内存
    nums_gen = (x * 2 for x in range(1000000))

    # yield 关键字定义生成器函数
    def fibonacci():
        a, b = 0, 1
        while True:
            yield a
            a, b = b, a + b

Q: Python 中的深拷贝和浅拷贝有什么区别?如何实现?
A: 浅拷贝(Shallow Copy):
- 创建新对象,但内部元素仍是原对象元素的引用
- 修改顶层元素不影响原对象,修改嵌套可变对象会影响原对象
- 实现方式:list.copy()、copy.copy()、切片 [:]、dict.copy()

深拷贝(Deep Copy):
- 递归复制所有层级,创建完全独立的新对象
- 修改任何层级都不影响原对象
- 实现方式:copy.deepcopy()

示例:
    import copy

    original = [[1, 2], [3, 4]]

    # 浅拷贝:外层是新列表,内层仍是引用
    shallow = copy.copy(original)
    shallow[0][0] = 99  # 会影响 original!original[0][0] 也变成 99

    # 深拷贝:完全独立
    deep = copy.deepcopy(original)
    deep[0][0] = 99  # 不影响 original

注意事项:
1. 深拷贝可能引发循环引用问题(copy 模块通过 memo 字典处理)
2. 深拷贝比浅拷贝慢,性能敏感场景慎用
3. 自定义类可通过实现 __copy__ 和 __deepcopy__ 方法控制拷贝行为

Q: Python 的闭包(Closure)是什么?有什么应用场景?
A: 闭包是指延伸了作用域的函数,它引用了自由变量(定义在函数外但被函数内部使用的变量)。
简单说:闭包 = 内层函数 + 引用的外层变量。

形成条件:
1. 有嵌套函数(函数内定义函数)
2. 内层函数引用外层函数的变量
3. 外层函数返回内层函数

示例:
    def make_counter():
        count = 0  # 自由变量
        def counter():
            nonlocal count
            count += 1
            return count
        return counter

    c = make_counter()
    c()  # 1
    c()  # 2

应用场景:
1. 装饰器:装饰器本质就是闭包,被装饰函数作为自由变量
2. 状态保持:如计数器、缓存,无需全局变量
3. 回调函数:GUI/异步编程中携带上下文
4. 工厂函数:根据参数生成定制化函数
5. 偏函数:固定部分参数生成新函数

关键点:
- 使用 nonlocal 关键字修改外层变量(Python 3+)
- 闭包变量是延迟绑定,循环中需注意(lambda 默认捕获变量引用)

Q: Python 中的上下文管理器(Context Manager)是什么?如何自定义?
A: 上下文管理器用于管理资源(文件、锁、连接)的获取与释放,通过 with 语句保证
资源在任何情况下(包括异常)都能被正确释放,避免资源泄漏。

两种实现方式:

方式一:实现 __enter__ 和 __exit__ 协议
    class MyResource:
        def __enter__(self):
            print("获取资源")
            return self
        def __exit__(self, exc_type, exc_val, exc_tb):
            print("释放资源")
            # 返回 True 会吞掉异常,返回 False/None 会继续抛出
            return False

    with MyResource() as r:
        print("使用资源")

方式二:使用 contextlib.contextmanager 装饰器
    from contextlib import contextmanager

    @contextmanager
    def my_resource():
        print("获取资源")
        try:
            yield "resource"  # yield 的值作为 as 变量
        finally:
            print("释放资源")

    with my_resource() as r:
        print(f"使用 {r}")

关键点:
1. __exit__ 的三个参数:异常类型、异常值、traceback
2. __exit__ 返回 True 可抑制异常(慎用)
3. 推荐使用 contextlib,代码更简洁
4. 可嵌套使用:with A() as a, B() as b:

Q: Python 中 *args 和 **kwargs 的作用是什么?
A: *args 和 **kwargs 用于函数定义时接收可变数量的参数,提升函数灵活性。

*args:
- 接收任意数量的位置参数,打包为元组(tuple)
- 名字 args 是约定俗成,可改为其他名(*nums 也可)
- 必须在普通位置参数之后

**kwargs:
- 接收任意数量的关键字参数,打包为字典(dict)
- 名字 kwargs 是约定俗成,可改为其他名
- 必须在 *args 之后

参数顺序(完整):
    def func(pos_only, /, normal, *args, kw_only, **kwargs):
        pass

示例:
    def show_info(name, *args, **kwargs):
        print(f"name: {name}")
        print(f"args: {args}")        # 元组
        print(f"kwargs: {kwargs}")    # 字典

    show_info("Alice", 25, "engineer", city="Beijing", lang="Python")
    # name: Alice
    # args: (25, 'engineer')
    # kwargs: {'city': 'Beijing', 'lang': 'Python'}

解包用法(函数调用时):
    def add(a, b): return a + b
    nums = [1, 2]
    add(*nums)  # 等价于 add(1, 2)

    opts = {"a": 1, "b": 2}
    add(**opts)  # 等价于 add(a=1, b=2)

常见应用:
1. 装饰器:wrapper(*args, **kwargs) 透传任意参数
2. 继承:子类调用父类方法透传参数
3. API 设计:灵活的配置接口

Q: Python 的列表推导式和生成器表达式有什么区别?
A: 语法差异:
- 列表推导式:[expr for x in iterable] —— 返回 list
- 生成器表达式:(expr for x in iterable) —— 返回 generator

核心区别:
1. 内存:列表立即分配所有元素内存;生成器按需生成,几乎不占内存
2. 求值:列表立即求值;生成器惰性求值
3. 迭代:列表可重复迭代;生成器只能迭代一次
4. 索引:列表支持索引 list[i];生成器不支持,只能 for 遍历
5. 性能:列表创建快但占内存;生成器创建快但每次 next 有开销

示例对比:
    # 列表推导式:立即生成 100 万元素
    squares_list = [x ** 2 for x in range(1000000)]
    print(type(squares_list))  # <class 'list'>
    print(squares_list[100])   # 支持索引

    # 生成器表达式:按需生成
    squares_gen = (x ** 2 for x in range(1000000))
    print(type(squares_gen))   # <class 'generator'>
    # squares_gen[100]         # 报错:不支持索引

使用建议:
1. 数据量小且需多次访问:用列表推导式
2. 数据量大或只需遍历一次:用生成器表达式
3. 作为函数参数时可省略外层括号:sum(x for x in range(10))
4. 链式处理大数据:用生成器表达式构建管道,节省内存

Q: Python 的面向对象中,类方法、静态方法和实例方法有什么区别?
A: 三种方法定义与调用方式不同:

实例方法(Instance Method):
- 第一个参数为 self(实例本身)
- 可访问实例属性、类属性
- 通过实例调用:obj.method()

类方法(Class Method):
- 使用 @classmethod 装饰器
- 第一个参数为 cls(类本身)
- 只能访问类属性,不能访问实例属性
- 可通过类或实例调用:ClassName.method() 或 obj.method()

静态方法(Static Method):
- 使用 @staticmethod 装饰器
- 无 self / cls 参数
- 不能访问实例属性或类属性(逻辑上独立)
- 可通过类或实例调用

示例:
    class MyClass:
        class_var = "I am class var"

        def instance_method(self):
            return f"实例方法,访问实例:{self}, 类变量:{MyClass.class_var}"

        @classmethod
        def class_method(cls):
            return f"类方法,访问类:{cls}, 类变量:{cls.class_var}"

        @staticmethod
        def static_method():
            return "静态方法,不访问实例或类"

使用场景:
1. 实例方法:操作实例状态(最常用)
2. 类方法:工厂方法(创建实例的替代构造器)、操作类级状态
3. 静态方法:与类相关但不需要类/实例数据的工具函数

Q: Python 中的魔法方法(Magic Methods)有哪些常用的?
A: 魔法方法是以双下划线开头和结尾的方法(__xxx__),由 Python 解释器自动调用,
用于实现对象的特定行为。

常用魔法方法分类:

1. 构造与初始化:
   - __new__(cls, ...):创建实例(通常用于不可变类型或单例)
   - __init__(self, ...):初始化实例
   - __del__(self):实例被销毁时调用(慎用,不可靠)

2. 字符串表示:
   - __str__(self):str(obj) / print(obj) 调用,面向用户
   - __repr__(self):repr(obj) 调用,面向开发者,应可重建对象

3. 比较运算:
   - __eq__/__ne__/__lt__/__le__/__gt__/__ge__:支持 ==, !=, <, <=, >, >=

4. 算术运算:
   - __add__/__sub__/__mul__/__truediv__:支持 +, -, *, /

5. 容器协议:
   - __len__(self):len(obj)
   - __getitem__(self, key):obj[key]
   - __setitem__(self, key, value):obj[key] = value
   - __contains__(self, item):item in obj

6. 迭代:
   - __iter__(self):返回迭代器
   - __next__(self):返回下一个值

7. 上下文管理:
   - __enter__/__exit__:支持 with 语句

8. 可调用对象:
   - __call__(self, ...):使实例可像函数一样调用 obj()

示例:
    class Vector:
        def __init__(self, x, y):
            self.x, self.y = x, y
        def __repr__(self):
            return f"Vector({self.x}, {self.y})"
        def __add__(self, other):
            return Vector(self.x + other.x, self.y + other.y)
        def __eq__(self, other):
            return self.x == other.x and self.y == other.y

Q: Python 中的异常处理机制是怎样的?如何自定义异常?
A: 异常处理使用 try-except-finally 结构,保证程序在错误发生时能优雅处理。

基本结构:
    try:
        # 可能抛出异常的代码
        result = 10 / 0
    except ZeroDivisionError as e:
        # 捕获特定异常
        print(f"除零错误: {e}")
    except (TypeError, ValueError) as e:
        # 捕获多种异常
        print(f"类型或值错误: {e}")
    except Exception as e:
        # 捕获所有异常(兜底,慎用)
        print(f"未知错误: {e}")
    else:
        # try 没有抛出异常时执行
        print("正常完成")
    finally:
        # 无论是否异常都执行(常用于资源清理)
        print("清理资源")

异常抛出:raise
    if value < 0:
        raise ValueError("value 不能为负数")

自定义异常:继承 Exception 或其子类
    class BusinessError(Exception):
        """业务逻辑异常基类"""
        pass

    class InsufficientBalanceError(BusinessError):
        def __init__(self, balance, amount):
            super().__init__(f"余额不足:当前 {balance},需要 {amount}")
            self.balance = balance
            self.amount = amount

最佳实践:
1. 捕获具体异常,避免裸 except
2. 不要用异常处理做流程控制(性能差且降低可读性)
3. finally 用于资源释放,保证执行
4. 自定义异常继承合适的基类,便于上层统一捕获
5. 异常链:raise NewError from old_error 保留原始异常

Q: Python 的内存管理和垃圾回收机制是怎样的?
A: Python 内存管理包含三部分:引用计数、标记清除、分代回收。

1. 引用计数(Reference Counting):
   - 每个对象维护一个引用计数器 ob_refcnt
   - 引用增加:赋值、传参、加入容器
   - 引用减少:del、变量离开作用域、容器移除
   - 计数归零时立即回收
   - 优点:即时回收,简单高效
   - 缺点:无法处理循环引用

2. 标记清除(Mark and Sweep):
   - 专门处理循环引用(如 a.b = b, b.a = a)
   - 从根对象出发,可达对象标记为存活,不可达对象清除
   - 仅针对容器对象(list/dict/instance 等)

3. 分代回收(Generational Collection):
   - 对象分三代:第 0 代(年轻)、第 1 代、第 2 代(年老)
   - 新对象进入第 0 代,经历 GC 未被回收则进入下一代
   - 年轻代扫描频繁,老年代扫描稀疏(基于"越老越不易变垃圾"假设)
   - 阈值:gc.get_threshold() 默认 (700, 10, 10)

手动控制:
    import gc
    gc.collect()           # 手动触发全代回收
    gc.disable()           # 禁用自动 GC(慎用)
    gc.get_referrers(obj)  # 查看引用 obj 的对象

内存优化技巧:
1. 使用 __slots__ 限制实例属性,节省内存
2. 大量字符串用 intern 机制或 str.join
3. 及时释放大对象(del + gc.collect)
4. 使用生成器而非列表处理大数据
5. 弱引用(weakref)避免增加引用计数

Q: Python 中如何实现单例模式(Singleton)?
A: 单例模式确保一个类只有一个实例,并提供全局访问点。Python 有多种实现方式:

方式一:模块级单例(最简单,Python 推荐方式)
    # singleton.py
    class Singleton:
        pass
    instance = Singleton()
    # 其他模块 from singleton import instance

方式二:__new__ 方法
    class Singleton:
        _instance = None
        def __new__(cls, *args, **kwargs):
            if cls._instance is None:
                cls._instance = super().__new__(cls)
            return cls._instance

方式三:装饰器
    def singleton(cls):
        instances = {}
        def get_instance(*args, **kwargs):
            if cls not in instances:
                instances[cls] = cls(*args, **kwargs)
            return instances[cls]
        return get_instance

    @singleton
    class Database:
        pass

方式四:元类
    class SingletonMeta(type):
        _instances = {}
        def __call__(cls, *args, **kwargs):
            if cls not in cls._instances:
                cls._instances[cls] = super().__call__(*args, **kwargs)
            return cls._instances[cls]

    class Database(metaclass=SingletonMeta):
        pass

方式五:线程安全单例(加锁)
    import threading
    class Singleton:
        _instance = None
        _lock = threading.Lock()
        def __new__(cls, *args, **kwargs):
            if cls._instance is None:
                with cls._lock:
                    if cls._instance is None:  # 双重检查
                        cls._instance = super().__new__(cls)
            return cls._instance

注意事项:
1. 模块级单例最 Pythonic,但延迟加载需额外处理
2. __new__ 方式简单,但需注意 __init__ 仍会被多次调用
3. 元类方式最优雅,适合通用框架
4. 多线程环境必须加锁

Q: Python 中 asyncio 协程和线程有什么区别?各自的适用场景?
A: 核心区别:

1. 并发模型:
   - 线程:抢占式多任务,由操作系统调度
   - 协程:协作式多任务,由程序主动让出控制权(await)

2. 切换开销:
   - 线程:内核级切换,开销大(微秒级)
   - 协程:用户态切换,开销极小(纳秒级)

3. 内存占用:
   - 线程:默认栈 8MB,千级线程即占大量内存
   - 协程:几 KB,可轻松创建十万级

4. GIL 影响:
   - 线程:受 GIL 限制,CPU 密集型无法并行
   - 协程:单线程内调度,无 GIL 争抢问题

5. 编程模型:
   - 线程:同步阻塞代码,加锁保护共享状态
   - 协程:async/await,需全程异步(传染性)

协程示例:
    import asyncio

    async def fetch_data(url):
        await asyncio.sleep(1)  # 模拟 I/O
        return f"data from {url}"

    async def main():
        # 并发执行多个协程
        results = await asyncio.gather(
            fetch_data("url1"),
            fetch_data("url2"),
            fetch_data("url3"),
        )
        print(results)

    asyncio.run(main())

适用场景:
- 线程:I/O 密集型传统代码、调用阻塞库(C 扩展)、简单并发
- 协程:高并发 I/O(网络爬虫、Web 服务器、WebSocket)、数据库连接池
- 多进程:CPU 密集型(数值计算、图像处理)

注意事项:
1. 协程需全程异步,调用阻塞函数会阻塞整个事件循环
2. 使用 asyncio.to_thread / run_in_executor 包装阻塞调用
3. 协程调试较难,异常栈不直观
4. 生产环境推荐 aiohttp/httpx/asyncpg 等原生异步库

Q: Python 中的元类(Metaclass)是什么?有什么实际用途?
A: 元类是"类的类",用于控制类的创建行为。普通类用于创建实例,元类用于创建类。
默认情况下,所有类都由 type 元类创建。

类创建过程:
    class MyClass(Base):
        x = 1
    # 等价于:MyClass = type('MyClass', (Base,), {'x': 1})

自定义元类:继承 type,重写 __new__ 或 __init__
    class MyMeta(type):
        def __new__(mcs, name, bases, namespace):
            # 在类创建前可修改 namespace
            cls = super().__new__(mcs, name, bases, namespace)
            # 在类创建后可修改类
            return cls

    class MyClass(metaclass=MyMeta):
        pass

实际用途:

1. ORM 框架(Django/SQLAlchemy):
   class Model(metaclass=ModelMeta):
       name = CharField(max_length=100)
   # 元类收集字段,生成数据库 schema

2. 接口/抽象类强制(abc.ABCMeta):
   from abc import ABCMeta, abstractmethod
   class Animal(metaclass=ABCMeta):
       @abstractmethod
       def speak(self): pass
   # 元类阻止实例化未实现抽象方法的子类

3. 单例模式(见前题)

4. 插件注册机制:
   class PluginMeta(type):
       registry = []
       def __init__(cls, name, bases, namespace):
           super().__init__(name, bases, namespace)
           if bases:  # 排除基类
               PluginMeta.registry.append(cls)

5. 自动添加方法/属性:
   class AutoMethodMeta(type):
       def __new__(mcs, name, bases, namespace):
           cls = super().__new__(mcs, name, bases, namespace)
           if not hasattr(cls, 'auto_method'):
               cls.auto_method = lambda self: "auto"
           return cls

注意事项:
1. 元类代码晦涩,优先考虑装饰器/类装饰器/__init_subclass__
2. Python 3.6+ 推荐用 __init_subclass__ 替代简单元类场景
3. 元类会"传染":子类也会使用父类的元类
4. 多重继承时,所有元类需有继承关系

Q: Python 中的数据类(dataclass)是什么?相比普通类有什么优势?
A: 数据类(dataclass)是 Python 3.7+ 引入的装饰器 @dataclass,用于自动生成
样板代码(__init__/__repr__/__eq__ 等),让数据承载类的定义更简洁。

基本用法:
    from dataclasses import dataclass, field

    @dataclass
    class Person:
        name: str
        age: int = 0
        tags: list = field(default_factory=list)

    p = Person("Alice", 25)
    print(p)  # Person(name='Alice', age=25, tags=[])

常用参数:
    @dataclass(init=True, repr=True, eq=True, order=False,
              frozen=False, slots=False)
    class MyClass:
        ...

- init:自动生成 __init__(默认 True)
- repr:自动生成 __repr__(默认 True)
- eq:自动生成 __eq__(默认 True)
- order:自动生成 __lt__/__le__/__gt__/__ge__(默认 False)
- frozen:不可变实例(默认 False,设 True 后无法修改属性)
- slots:使用 __slots__ 节省内存(Python 3.10+)

field 函数:
    @dataclass
    class Example:
        # 可变默认值必须用 default_factory
        items: list = field(default_factory=list)
        # 自定义初始化
        name: str = field(default="anon", init=False)
        # repr 中隐藏
        secret: str = field(default="", repr=False)

优势对比:
普通类:
    class Person:
        def __init__(self, name, age):
            self.name = name
            self.age = age
        def __repr__(self):
            return f"Person(name={self.name}, age={self.age})"
        def __eq__(self, other):
            return self.name == other.name and self.age == other.age

数据类(等价,更简洁):
    @dataclass
    class Person:
        name: str
        age: int

适用场景:
1. 数据传输对象(DTO)/值对象
2. 配置类
3. 替代 namedtuple(更灵活,支持默认值和方法)
4. ORM 模型基类

Q: Python 中如何实现多进程?multiprocessing 模块的核心用法?
A: multiprocessing 模块用于绕过 GIL 实现真正的并行计算,适合 CPU 密集型任务。

核心组件:
1. Process:创建进程
2. Pool:进程池(推荐,管理方便)
3. Queue/Pipe:进程间通信
4. Value/Array/Manager:共享内存

创建进程:
    from multiprocessing import Process

    def worker(num):
        print(f"进程 {num}")

    if __name__ == "__main__":
        p = Process(target=worker, args=(1,))
        p.start()
        p.join()  # 等待进程结束

进程池(推荐方式):
    from multiprocessing import Pool

    def square(x):
        return x * x

    if __name__ == "__main__":
        with Pool(processes=4) as pool:
            # 同步:apply
            result = pool.apply(square, (5,))

            # 异步:apply_async
            result = pool.apply_async(square, (5,))
            print(result.get())

            # 批量:map(阻塞,有序)
            results = pool.map(square, [1, 2, 3, 4, 5])

            # 批量:imap(惰性,有序)
            for r in pool.imap(square, range(10)):
                print(r)

            # 批量:starmap(多参数)
            results = pool.starmap(lambda a, b: a + b, [(1, 2), (3, 4)])

进程间通信:
    from multiprocessing import Queue, Pipe

    # Queue:多生产多消费
    q = Queue()
    q.put("data")
    data = q.get()

    # Pipe:双向管道(两端的连接对象)
    parent_conn, child_conn = Pipe()
    parent_conn.send("hello")
    msg = child_conn.recv()

共享状态:
    from multiprocessing import Value, Array, Manager

    # Value:单个值
    counter = Value('i', 0)  # 'i' 表示整数

    # Array:数组
    arr = Array('i', [1, 2, 3])

    # Manager:跨进程共享复杂对象(列表/字典)
    manager = Manager()
    shared_dict = manager.dict()
    shared_list = manager.list()

注意事项:
1. 必须在 if __name__ == "__main__": 中启动(Windows 必需)
2. 进程间不能共享内存对象(需用 Queue/Manager/Value)
3. 进程启动开销大(毫秒级),任务过小不划算
4. 序列化:参数和返回值必须可 pickle
5. 进程数建议 <= CPU 核心数

Q: Python 中如何处理大数据集?有哪些优化策略?
A: 大数据集处理需从内存、计算、I/O 三方面优化:

1. 内存优化:
   - 使用生成器/迭代器避免一次性加载
   - 使用 __slots__ 减少对象内存
   - 使用 numpy/pandas 数组而非 Python 列表(内存紧凑 10 倍以上)
   - 使用 array 模块处理同类型数值
   - 及时 del 不再使用的对象
   - 分块处理(chunk)

2. 分块读取示例:
   def read_large_file(path, chunk_size=10000):
       with open(path) as f:
           chunk = []
           for i, line in enumerate(f):
               chunk.append(line)
               if len(chunk) >= chunk_size:
                   yield chunk
                   chunk = []
           if chunk:
               yield chunk

   for chunk in read_large_file("big.csv"):
       process(chunk)

3. 计算优化:
   - 向量化运算(numpy/pandas,避免 Python 循环)
   - 使用 numba/cython 加速数值计算
   - 多进程处理 CPU 密集型(multiprocessing)
   - 协程处理 I/O 密集型(asyncio)
   - 缓存计算结果(functools.lru_cache)

4. 缓存示例:
   from functools import lru_cache

   @lru_cache(maxsize=128)
   def fibonacci(n):
       if n < 2:
           return n
       return fibonacci(n - 1) + fibonacci(n - 2)

5. I/O 优化:
   - 批量读写而非单条(数据库 executemany)
   - 异步 I/O(aiofiles/aiohttp)
   - 压缩存储(gzip/zstd)
   - 使用内存映射(mmap)处理大文件

6. mmap 示例:
   import mmap
   with open("big.bin", "r+b") as f:
       mm = mmap.mmap(f.fileno(), 0)  # 映射整个文件
       # 像操作内存一样操作文件
       mm.seek(0)
       data = mm.read(1024)
       mm.close()

7. 数据库优化:
   - 使用连接池(避免频繁建连)
   - 批量插入 executemany
   - 索引优化(EXPLAIN 分析)
   - 流式查询(fetchmany 而非 fetchall)

8. 分布式处理(超大数据):
   - Dask:pandas/numpy 的分布式版本
   - Ray:通用分布式计算
   - PySpark:大数据生态
   - multiprocessing + 分片:单机多核并行
