from __utils__ import getSelf, getVar
self = getSelf("角色1")
def when_start():
    print(getVar("变量1", self), getVar("变量2", self))
self.register_when_start(when_start)