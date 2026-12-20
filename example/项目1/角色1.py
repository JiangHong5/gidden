from __utils__ import getSelf, getVar
self = getSelf("角色1", screen=0)
self.define_private_vars({
    "变量1": 0,
    "金币": 0,
})


def when_start():
    # “变量1”同时存在于全局和本角色中，因此生成器需要明确作用域。
    print(
        getVar("变量1", self, scope="global"),
        getVar("金币", self, scope="private"),
    )


self.register_when_start(when_start)


# 示例：条件积木使用 callable；Runtime 只在 False -> True 时触发一次。
# def when():
#     print("金币大于 10")
# self.register_when(
#     when,
#     lambda: getVar("金币", self, scope="private") > 10,
# )


# 示例：角色被点击。
# def when_be_clicked():
#     print("角色1 被点击")
# self.register_when_be_clicked(when_be_clicked)
