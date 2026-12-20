# Kitten Python Runtime 初稿改进版

当前版本先解决框架骨架，不实现图片、声音、碰撞和真正的渲染器。

## 文件职责

- `__runtime__.py`：`Global`、`Actor`、`Runtime`、事件调度和变量访问。
- `__utils__.py`：给生成后的角色脚本使用的薄 API，例如 `getSelf/getVar/setVar/changeVar`。
- `__starter__.py`：项目配置、创建角色、加载角色脚本、启动 Runtime。
- `角色*.py`：由积木生成的角色代码。

## 为什么不让 `__utils__.py` 导入 `__starter__.py`

这样可以避免将来出现：

`__starter__ -> 角色1 -> __utils__ -> __starter__`

的循环导入。

## 变量同名

如果一个变量名同时存在于全局和角色私有作用域，`scope="auto"` 会主动报错。
代码生成器应该根据积木内部保存的变量 ID / 作用域生成：

```python
getVar("变量1", self, scope="global")
getVar("变量1", self, scope="private")
```

如果名字只存在于一个作用域，原来的：

```python
getVar("金币", self)
```

仍然可以使用。

## 事件

- `register_when_start`：开始时触发。
- `register_when`：条件从 `False -> True` 时触发。
- `register_when_be_clicked`：由 `runtime.emit_click(...)` 触发；以后接到图形/鼠标层即可。

事件回调目前使用 daemon thread 运行。这让普通 `def when_*()` 中的阻塞代码不会直接卡死 Runtime 主循环，适合作为第一版原型；如果以后要精确复刻 Kitten/Scratch 的并发、等待、停止脚本和广播并等待，建议把这里替换成自己的协程/VM 调度器。
