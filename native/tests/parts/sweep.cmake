# Discord 网关测试
ibkr_test(tst_discord_gateway)
# 测试本身总要 QTcpServer:Network 无条件链上,不看有没有装 WebSockets(CI 曾因此在这里编不过)
target_link_libraries(tst_discord_gateway PRIVATE ibkr_util Qt6::Test Qt6::Network)
find_package(Qt6 QUIET COMPONENTS WebSockets)  # 导入目标只在调用它的目录里看得见
if(TARGET ibkr_discord_ws AND TARGET Qt6::WebSockets)
    target_link_libraries(tst_discord_gateway PRIVATE ibkr_discord_ws Qt6::WebSockets Qt6::Network)
    target_compile_definitions(tst_discord_gateway PRIVATE IBKR_HAVE_DISCORD_WS=1)
endif()
