package com.sst.chainalarm

import android.content.Context
import com.sst.chainalarm.core.Engine
import com.sst.chainalarm.core.Store
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * 프로세스 단위 싱글턴. 저장소와 엔진 접근을 직렬화한다.
 * 데이터는 기기 보호 저장소(Direct Boot)에 두어, 재부팅 후 잠금 해제 전에도 알람이 울리게 한다.
 */
object Repo {
    private var store: Store? = null
    private var engine: Engine? = null
    private val _changes = MutableStateFlow(0)
    val changes: StateFlow<Int> = _changes

    fun <T> use(ctx: Context, block: (Store, Engine) -> T): T = synchronized(this) {
        if (store == null) {
            val dp = ctx.applicationContext.createDeviceProtectedStorageContext()
            val s = Store(dp.filesDir).apply { load() }
            store = s
            engine = Engine(s)
            if (s.recovered.isNotEmpty()) {
                val files = s.recovered.toList()
                s.recovered.clear()
                Notifications.recovered(ctx, files)
            }
        }
        block(store!!, engine!!)
    }

    fun changed() {
        _changes.value = _changes.value + 1
    }
}
