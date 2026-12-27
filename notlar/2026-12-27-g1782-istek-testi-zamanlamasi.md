# G-1782 · Yapay zekâ isteği testinin zamanlaması

`test_ai_request_carries_the_wish_and_the_page_settings` GitHub'da ara sıra düşüyordu. Test oturum listesi isteğini bir kez
kesiyordu; sayfa yavaş açılınca o tek kesintiyi sayfanın kendi açılış isteği tüketiyordu. İstek artık hata görünene kadar kesik
kalır. Program değişmedi. Eski test, açılış isteği elle geciktirilince her seferinde düştü; yenisi aynı koşulda geçti.
