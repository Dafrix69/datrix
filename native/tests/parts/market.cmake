# market 组的测试
ibkr_test(tst_ma_touch js_fixture.h)
target_link_libraries(tst_ma_touch PRIVATE ibkr_analysis Qt6::Test)
ibkr_test(tst_alerts js_fixture.h)
target_link_libraries(tst_alerts PRIVATE ibkr_analysis Qt6::Test)
ibkr_test(tst_macro js_fixture.h)
target_link_libraries(tst_macro PRIVATE ibkr_analysis Qt6::Test)
ibkr_test(tst_market_symbols js_fixture.h)
target_link_libraries(tst_market_symbols PRIVATE ibkr_analysis Qt6::Test)
