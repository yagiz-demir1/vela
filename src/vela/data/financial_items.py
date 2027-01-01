"""Finansal tabloların ayrıntılı kalem kataloğu (G-900): kaynaktaki kalem → tablo, Türkçe ad, birim türü.

Her satır: `tablo|kaynak:anahtar;…|Türkçe ad|tür`. Kaynaklar:

- `y`: Yahoo satır adı (yfinance'in yazdığı biçimde; ör. "Otherunder Preferred Stock Dividend").
- `s`: SEC us-gaap etiketleri; şirketler farklı etiket kullanır, dönem başına dolu ilk etiket alınır.
- `i`, `k`, `r`: İş Yatırım kalem kodları (sanayi `XI_29`, banka ve sigorta `UFRS`/`UFRS_K`). Sigortada sadece ana
  satırlar vardır (405 kodun alt kırılımları yok).
- `a`: katılım bankası (ALBRK, `UFRS_K`): aynı grup, ama kodlar bankanınkinden farklı kalemleri gösterir (`2A` mevduat
  değil toplanan fonlar, `2NA` ödenmiş sermaye). Ana satırlar ve başlıca alt kırılımlar vardır.

Tür: boş = para, `h` = hisse başı tutar, `p` = pay sayısı, `o` = oran. Kodlar ve Yahoo adları 22.12.2026'da canlı
kaynaklardan (THYAO, EREGL, SAHOL, EKGYO, BIMAS, GARAN, ISCTR, AKGRT, TURSG, ANHYT; AAPL, JPM, SAP.DE, HSBA.L, 7203.T)
okundu; SEC etiketleri us-gaap taksonomisiyle karşılaştırıldı. İngilizce ve Almanca adlar `static/i18n/*.json`'dadır.
"""

from __future__ import annotations

from typing import NamedTuple

TABLES = {"gelir": "income", "bilanco": "balance", "nakit": "cashflow"}
KINDS = {"": "money", "h": "per_share", "p": "shares", "o": "rate"}


class Item(NamedTuple):
    table: str  # "income", "balance", "cashflow"
    keys: tuple[str, ...]  # bu kaynaktaki anahtarlar (SEC'te öncelik sırasıyla)
    title: str
    kind: str


_CATALOG = """\
gelir|y:Total Revenue;s:Revenues,RevenueFromContractWithCustomerExcludingAssessedTax,SalesRevenueNet,RevenueFromContractWithCustomerIncludingAssessedTax,SalesRevenueGoodsNet;i:3C|Hasılat
gelir|y:Operating Revenue|Faaliyet hasılatı
gelir|s:RevenuesNetOfInterestExpense|Faiz gideri düşülmüş hasılat
gelir|s:InterestAndDividendIncomeOperating|Faiz ve temettü geliri
gelir|s:InterestIncomeExpenseNet|Net faiz geliri (banka)
gelir|s:NoninterestIncome|Faiz dışı gelir
gelir|s:ProvisionForLoanLeaseAndOtherLosses|Kredi zararı karşılığı
gelir|s:NoninterestExpense|Faiz dışı gider
gelir|i:4BC|Yurt içi satışlar
gelir|i:4BD|Yurt dışı satışlar
gelir|y:Cost Of Revenue;s:CostOfRevenue,CostOfGoodsAndServicesSold;i:3CA|Satışların maliyeti
gelir|i:3CAA|Ticari faaliyetlerden diğer kâr (zarar)
gelir|i:3CAB|Ticari faaliyetlerden brüt kâr (zarar)
gelir|i:3CAC|Finans faaliyetlerinden gelirler (faiz, ücret, prim, komisyon)
gelir|i:3CAD|Finans faaliyetlerinden giderler (faiz, ücret, prim, komisyon)
gelir|i:3CAE|Finans faaliyetlerinden diğer kâr (zarar)
gelir|i:3CAF|Finans faaliyetlerinden brüt kâr (zarar)
gelir|i:3CB|Brüt kâr öncesi diğer gelir ve giderler
gelir|y:Gross Profit;s:GrossProfit;i:3D|Brüt kâr
gelir|y:Operating Expense;s:OperatingExpenses|Faaliyet giderleri
gelir|y:Research And Development;s:ResearchAndDevelopmentExpense;i:3DC|Araştırma ve geliştirme giderleri
gelir|y:Selling General And Administration;s:SellingGeneralAndAdministrativeExpense|Satış ve genel yönetim giderleri
gelir|y:Selling And Marketing Expense;s:SellingAndMarketingExpense;i:3DA|Satış ve pazarlama giderleri
gelir|y:General And Administrative Expense;s:GeneralAndAdministrativeExpense;i:3DB|Genel yönetim giderleri
gelir|y:Other Gand A|Diğer genel yönetim giderleri
gelir|y:Salaries And Wages;s:LaborAndRelatedExpense|Personel giderleri
gelir|y:Occupancy And Equipment;s:OccupancyNet|Bina ve ekipman giderleri
gelir|y:Professional Expense And Contract Services Expense;s:ProfessionalFees|Danışmanlık ve dış hizmet giderleri
gelir|y:Insurance And Claims|Sigorta ve tazminat giderleri
gelir|y:Rent And Landing Fees|Kira ve iniş ücretleri
gelir|y:Depreciation And Amortization In Income Statement;s:DepreciationDepletionAndAmortization,DepreciationAndAmortization;i:4B|Amortisman ve itfa giderleri
gelir|y:Depreciation Income Statement|Amortisman gideri (maddi varlıklar)
gelir|y:Amortization;s:AmortizationOfIntangibleAssets|İtfa gideri (maddi olmayan varlıklar)
gelir|i:4BA|Kıdem tazminatı
gelir|y:Other Non Interest Expense|Diğer faiz dışı giderler
gelir|y:Other Operating Expenses;i:3DE|Diğer faaliyet giderleri
gelir|i:3DD|Diğer faaliyet gelirleri
gelir|s:OtherOperatingIncomeExpenseNet|Diğer faaliyet gelir ve giderleri (net)
gelir|i:3DEA|Faaliyet kârı öncesi diğer gelir ve giderler
gelir|s:CostsAndExpenses;y:Total Expenses|Toplam giderler
gelir|y:Operating Income;s:OperatingIncomeLoss;i:3DF|Esas faaliyet kârı
gelir|y:Total Operating Income As Reported|Esas faaliyet kârı (şirketin bildirdiği)
gelir|i:3H|Net faaliyet kârı (zararı)
gelir|i:3HA|Yatırım faaliyetlerinden gelirler
gelir|i:3HAA|Yatırım faaliyetlerinden giderler
gelir|i:3HAB|Diğer gelir ve giderler
gelir|y:Earnings From Equity Interest;s:IncomeLossFromEquityMethodInvestments;i:3HAC|Özkaynak yöntemiyle değerlenen yatırımlardan kâr (zarar)
gelir|i:3HACA|Finansman gideri öncesi faaliyet kârı (zararı)
gelir|i:3HB|Finansal gelirler
gelir|i:3HC|Finansal giderler
gelir|i:4BB|Finansman giderleri
gelir|y:Net Interest Income|Net faiz geliri
gelir|y:Interest Income|Faiz geliri
gelir|y:Interest Expense;s:InterestExpense|Faiz gideri
gelir|y:Net Non Operating Interest Income Expense|Faaliyet dışı net faiz geliri (gideri)
gelir|y:Interest Income Non Operating;s:InvestmentIncomeInterest|Faaliyet dışı faiz geliri
gelir|y:Interest Expense Non Operating;s:InterestExpenseNonoperating|Faaliyet dışı faiz gideri
gelir|y:Total Other Finance Cost|Diğer finansman maliyetleri
gelir|y:Other Income Expense;s:NonoperatingIncomeExpense|Faaliyet dışı diğer gelir (gider)
gelir|y:Other Non Operating Income Expenses;s:OtherNonoperatingIncomeExpense|Sınıflanmamış faaliyet dışı gelir (gider)
gelir|y:Special Income Charges|Tek seferlik gelir ve giderler
gelir|y:Other Special Charges|Diğer tek seferlik giderler
gelir|y:Restructuring And Mergern Acquisition;s:RestructuringCharges|Yeniden yapılanma ve birleşme giderleri
gelir|y:Write Off|Kayıttan silmeler
gelir|y:Impairment Of Capital Assets;s:AssetImpairmentCharges|Varlık değer düşüklüğü
gelir|s:GoodwillImpairmentLoss|Şerefiye değer düşüklüğü
gelir|y:Gain On Sale Of Security|Menkul kıymet satış kârı
gelir|y:Gain On Sale Of Business|İş kolu satış kârı
gelir|y:Total Unusual Items|Olağan dışı kalemler toplamı
gelir|y:Total Unusual Items Excluding Goodwill|Olağan dışı kalemler (şerefiye hariç)
gelir|i:3HCA|Vergi öncesi diğer gelir ve giderler
gelir|y:Pretax Income;s:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest,IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments;i:3I|Vergi öncesi kâr
gelir|y:Tax Provision;s:IncomeTaxExpenseBenefit|Vergi gideri
gelir|i:3IA|Vergi geliri (gideri)
gelir|i:3IB|Dönem vergi geliri (gideri)
gelir|i:3IC|Ertelenmiş vergi geliri (gideri)
gelir|i:3ID|Diğer vergi geliri (gideri)
gelir|y:Net Income Continuous Operations;s:IncomeLossFromContinuingOperations;i:3J|Sürdürülen faaliyetlerden net kâr
gelir|y:Net Income Discontinuous Operations;s:IncomeLossFromDiscontinuedOperationsNetOfTax;i:3KA|Durdurulan faaliyetlerden net kâr
gelir|y:Net Income Including Noncontrolling Interests;s:ProfitLoss;i:3L|Net kâr (azınlık payı dahil)
gelir|y:Minority Interests;s:NetIncomeLossAttributableToNoncontrollingInterest;i:3LB|Azınlık payına düşen kâr
gelir|y:Net Income;s:NetIncomeLoss;i:3Z|Net kâr
gelir|y:Preferred Stock Dividends;s:PreferredStockDividendsIncomeStatementImpact|İmtiyazlı hisse temettüleri
gelir|y:Otherunder Preferred Stock Dividend|İmtiyazlı hisselere ilişkin diğer ödemeler
gelir|y:Net Income Common Stockholders;s:NetIncomeLossAvailableToCommonStockholdersBasic|Adi hissedarlara kalan net kâr
gelir|y:Average Dilution Earnings|Sulandırma etkisi (kâr)
gelir|y:Diluted NI Availto Com Stockholders|Adi hissedarlara kalan net kâr (sulandırılmış)
gelir|y:Net Income From Continuing And Discontinued Operation|Sürdürülen ve durdurulan faaliyetlerden net kâr
gelir|y:Net Income From Continuing Operation Net Minority Interest|Sürdürülen faaliyetlerden net kâr (azınlık payı hariç)
gelir|s:ComprehensiveIncomeNetOfTax|Toplam kapsamlı gelir
gelir|y:Normalized Income|Normalleştirilmiş net kâr
gelir|y:EBITDA|FAVÖK
gelir|y:EBIT|FVÖK
gelir|y:Normalized EBITDA|Normalleştirilmiş FAVÖK
gelir|y:Reconciled Cost Of Revenue|Satışların maliyeti (uyarlanmış)
gelir|y:Reconciled Depreciation|Amortisman (uyarlanmış)
gelir|y:Tax Effect Of Unusual Items|Olağan dışı kalemlerin vergi etkisi
gelir|y:Tax Rate For Calcs|Hesaplarda kullanılan vergi oranı|o
gelir|y:Basic EPS;s:EarningsPerShareBasic;i:3ZD|Hisse başı kâr (temel)|h
gelir|y:Diluted EPS;s:EarningsPerShareDiluted;i:3ZE|Hisse başı kâr (sulandırılmış)|h
gelir|i:3ZF|Sürdürülen faaliyetlerden hisse başı kâr|h
gelir|i:3ZG|Sürdürülen faaliyetlerden hisse başı kâr (sulandırılmış)|h
gelir|y:Dividend Per Share;s:CommonStockDividendsPerShareDeclared|Hisse başı temettü|h
gelir|y:Basic Average Shares;s:WeightedAverageNumberOfSharesOutstandingBasic|Ortalama pay sayısı (temel)|p
gelir|y:Diluted Average Shares;s:WeightedAverageNumberOfDilutedSharesOutstanding|Ortalama pay sayısı (sulandırılmış)|p
gelir|k:3A|Faiz gelirleri
gelir|k:3AA|Kredilerden alınan faizler
gelir|k:3AB|Zorunlu karşılıklardan alınan faizler
gelir|k:3AC|Bankalardan alınan faizler
gelir|k:3AD|Para piyasası işlemlerinden alınan faizler
gelir|k:3AE|Menkul değerlerden alınan faizler
gelir|k:3AF|Alım satım amaçlı varlıklardan alınan faizler
gelir|k:3AG|Gerçeğe uygun değerle ölçülen varlıklardan alınan faizler
gelir|k:3AH|Satılmaya hazır varlıklardan alınan faizler
gelir|k:3AJ|Vadeye kadar tutulacak yatırımlardan alınan faizler
gelir|k:3AK;a:3AAI|Finansal kiralama gelirleri
gelir|k:3AL|Diğer faiz gelirleri
gelir|k:3B|Faiz giderleri
gelir|k:3BA|Mevduata verilen faizler
gelir|k:3BB|Kullanılan kredilere verilen faizler
gelir|k:3BC|Para piyasası işlemlerine verilen faizler
gelir|k:3BD|İhraç edilen menkul kıymetlere verilen faizler
gelir|k:3BE|Diğer faiz giderleri
gelir|k:3C|Net faiz geliri (gideri)
gelir|k:3CA;a:3AAS|Net ücret ve komisyon gelirleri
gelir|k:3CAA;a:3AAT|Alınan ücret ve komisyonlar
gelir|k:3CAB|Gayri nakdi kredilerden alınan ücretler
gelir|k:3CAC|Diğer alınan ücret ve komisyonlar
gelir|k:3CAD;a:3AAY|Verilen ücret ve komisyonlar
gelir|k:3CAE|Gayri nakdi kredilere verilen ücretler
gelir|k:3CAF|Diğer verilen ücret ve komisyonlar
gelir|k:3CB;a:3ABB|Temettü gelirleri
gelir|k:3CC;a:3ABC|Ticari kâr (zarar)
gelir|k:3CCA;a:3ABD|Sermaye piyasası işlemleri kârı (zararı)
gelir|k:3CCB;a:3ABE|Türev işlemlerden kâr (zarar)
gelir|k:3CCC;a:3ABF|Kambiyo kârı (zararı)
gelir|k:3CD;a:3ABG|Diğer faaliyet gelirleri
gelir|k:3CE;a:3ABH|Faaliyet gelirleri toplamı
gelir|k:3CF;a:3ABI|Kredi ve alacak değer düşüş karşılığı
gelir|k:3CG;a:3ABJ|Diğer faaliyet giderleri
gelir|k:3CH;a:3ABK|Net faaliyet kârı (zararı)
gelir|k:3CI|Birleşme sonrası gelir yazılan fazlalık
gelir|k:3CJ;a:3ABM|Özkaynak yöntemiyle değerlenen yatırımlardan kâr (zarar)
gelir|k:3CK|Net parasal pozisyon kârı (zararı)
gelir|k:3CL;a:3ABO|Vergi öncesi kâr
gelir|k:3CM;a:3ABP|Vergi karşılığı
gelir|k:3CMA;a:3ABR|Cari vergi karşılığı
gelir|k:3CMB;a:3ABS|Ertelenmiş vergi karşılığı
gelir|k:3CN;a:3ABT|Sürdürülen faaliyetlerden net kâr
gelir|k:3CO|Durdurulan faaliyetlerden gelirler
gelir|k:3COA|Satış amaçlı duran varlık gelirleri
gelir|k:3COB|İştirak ve bağlı ortaklık satış kârları
gelir|k:3COC|Durdurulan faaliyetlerden diğer gelirler
gelir|k:3CP|Durdurulan faaliyetlerden giderler
gelir|k:3CPA|Satış amaçlı duran varlık giderleri
gelir|k:3CPB|İştirak ve bağlı ortaklık satış zararları
gelir|k:3CPC|Durdurulan faaliyetlerden diğer giderler
gelir|k:3CR|Durdurulan faaliyetler vergi öncesi kârı
gelir|k:3CS|Durdurulan faaliyetler vergi karşılığı
gelir|k:3CSA|Durdurulan faaliyetler cari vergi karşılığı
gelir|k:3CSB|Durdurulan faaliyetler ertelenmiş vergi karşılığı
gelir|k:3CT;a:3ACH|Durdurulan faaliyetlerden net kâr
gelir|k:3D|Diğer kâr (zarar)
gelir|k:3Z;a:3Z|Net kâr (azınlık payı dahil)
gelir|k:3ZA;a:3ZA|Net kâr (grubun payı)
gelir|k:3ZB|Azınlık payına düşen kâr
gelir|k:3ZC|Hisse başı kâr (temel)|h
gelir|r:3A|Hayat dışı teknik gelir
gelir|r:3B|Hayat dışı teknik gider
gelir|r:3C|Hayat dışı teknik denge
gelir|r:3D|Hayat teknik gelir
gelir|r:3E|Hayat teknik gider
gelir|r:3F|Hayat teknik denge
gelir|r:3FA|Emeklilik teknik gelir
gelir|r:3FJ|Emeklilik teknik gider
gelir|r:3FK|Emeklilik teknik denge
gelir|r:3K|Genel teknik denge
gelir|r:3L|Yatırım gelirleri
gelir|r:3M|Yatırım giderleri
gelir|r:3N|Diğer ve olağan dışı faaliyetlerden gelir (gider)
gelir|r:3ZA|Vergi öncesi kâr
gelir|r:3ZB|Vergi karşılığı
gelir|r:3Z|Net kâr
bilanco|y:Total Assets;s:Assets;i:1BL;k:1Z;a:1Z;r:1Z|Toplam varlıklar
bilanco|y:Current Assets;s:AssetsCurrent;i:1A;r:1H|Dönen varlıklar
bilanco|y:Cash Cash Equivalents And Short Term Investments;s:CashCashEquivalentsAndShortTermInvestments|Nakit ve kısa vadeli yatırımlar
bilanco|y:Cash And Cash Equivalents;s:CashAndCashEquivalentsAtCarryingValue,CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents;i:1AA;r:1A|Nakit ve benzerleri
bilanco|y:Cash Financial;s:CashAndDueFromBanks|Kasa ve bankalar
bilanco|y:Cash Equivalents|Nakit benzerleri
bilanco|y:Cash Cash Equivalents And Federal Funds Sold|Nakit, benzerleri ve bankalara verilen kısa vadeli fonlar
bilanco|y:Other Short Term Investments;s:MarketableSecuritiesCurrent,ShortTermInvestments;i:1AB|Kısa vadeli finansal yatırımlar
bilanco|y:Receivables|Alacaklar toplamı
bilanco|y:Accounts Receivable;s:AccountsReceivableNetCurrent;i:1AC|Ticari alacaklar
bilanco|y:Receivables Adjustments Allowances|Alacak karşılıkları
bilanco|y:Taxes Receivable|Vergi alacakları
bilanco|y:Other Receivables;s:NontradeReceivablesCurrent;i:1AE;r:1E|Diğer alacaklar
bilanco|i:1AD|Finans faaliyetlerinden alacaklar
bilanco|r:1B|Finansal varlıklar ve riski sigortalılara ait yatırımlar
bilanco|r:1C|Esas faaliyetlerden alacaklar
bilanco|r:1D|İlişkili taraflardan alacaklar
bilanco|r:1F|Gelecek aylara ait giderler ve gelir tahakkukları
bilanco|i:1AEA|Müşteri sözleşmelerinden doğan varlıklar
bilanco|y:Inventory;s:InventoryNet;i:1AF|Stoklar
bilanco|y:Raw Materials;s:InventoryRawMaterialsNetOfReserves|Hammadde stoku
bilanco|y:Work In Process;s:InventoryWorkInProcessNetOfReserves|Yarı mamul stoku
bilanco|y:Finished Goods;s:InventoryFinishedGoodsNetOfReserves|Mamul stoku
bilanco|y:Other Inventories|Diğer stoklar
bilanco|i:1AG|Canlı varlıklar
bilanco|y:Prepaid Assets;s:PrepaidExpenseCurrent|Peşin ödenen giderler
bilanco|s:PrepaidExpenseAndOtherAssetsCurrent|Peşin ödenen giderler ve diğer dönen varlıklar
bilanco|y:Current Deferred Assets|Ertelenmiş varlıklar (kısa vadeli)
bilanco|y:Assets Held For Sale Current;s:AssetsHeldForSaleNotPartOfDisposalGroupCurrent;i:1AJ|Satış amaçlı duran varlıklar
bilanco|y:Other Current Assets;s:OtherAssetsCurrent;i:1AH;r:1G|Diğer dönen varlıklar
bilanco|i:1AI|Dönen varlıklar ara toplamı
bilanco|y:Total Non Current Assets;s:AssetsNoncurrent;i:1AK;r:1S|Duran varlıklar
bilanco|y:Net PPE;s:PropertyPlantAndEquipmentNet;i:1BG;r:1N|Maddi duran varlıklar
bilanco|y:Gross PPE;s:PropertyPlantAndEquipmentGross|Maddi duran varlıklar (brüt)
bilanco|y:Accumulated Depreciation;s:AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment|Birikmiş amortisman
bilanco|y:Properties|Gayrimenkuller
bilanco|y:Land And Improvements;s:Land|Arazi ve düzenlemeler
bilanco|y:Buildings And Improvements|Binalar
bilanco|y:Machinery Furniture Equipment|Makine, mobilya ve ekipman
bilanco|y:Construction In Progress|Yapılmakta olan yatırımlar
bilanco|y:Leases|Kiralanan varlıklar (özel maliyetler)
bilanco|y:Other Properties|Diğer maddi varlıklar
bilanco|s:OperatingLeaseRightOfUseAsset;i:1BFAA|Kullanım hakkı varlıkları
bilanco|y:Goodwill And Other Intangible Assets;s:IntangibleAssetsNetIncludingGoodwill|Şerefiye ve maddi olmayan varlıklar
bilanco|y:Goodwill;s:Goodwill;i:1BGA;k:1AOA|Şerefiye
bilanco|y:Other Intangible Assets;s:FiniteLivedIntangibleAssetsNet,IntangibleAssetsNetExcludingGoodwill;i:1BH;r:1O|Maddi olmayan duran varlıklar
bilanco|y:Investments And Advances|Yatırımlar ve avanslar
bilanco|y:Long Term Equity Investment;s:EquityMethodInvestments;i:1BD|Özkaynak yöntemiyle değerlenen yatırımlar
bilanco|y:Investmentsin Associatesat Cost|İştirakler (maliyetle)
bilanco|y:Investmentsin Joint Venturesat Cost|İş ortaklıkları (maliyetle)
bilanco|y:Investmentsin Subsidiariesat Cost|Bağlı ortaklıklar (maliyetle)
bilanco|y:Investment Properties;i:1BF;k:1AP|Yatırım amaçlı gayrimenkuller
bilanco|y:Investmentin Financial Assets;s:MarketableSecuritiesNoncurrent,LongTermInvestments;i:1BC;r:1M|Finansal yatırımlar (uzun vadeli)
bilanco|y:Available For Sale Securities|Satılmaya hazır menkul kıymetler
bilanco|y:Held To Maturity Securities|Vadeye kadar tutulacak menkul kıymetler
bilanco|y:Trading Securities|Alım satım amaçlı menkul kıymetler
bilanco|y:Financial Assets Designatedas Fair Value Through Profitor Loss Total|Gerçeğe uygun değeri kâr zarara yansıtılan varlıklar
bilanco|y:Financial Assets|Finansal varlıklar
bilanco|y:Other Investments;s:OtherLongTermInvestments|Diğer yatırımlar
bilanco|y:Net Loan;s:LoansAndLeasesReceivableNetReportedAmount,FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss|Krediler (net)
bilanco|i:1B|Ticari alacaklar (uzun vadeli)
bilanco|i:1BA|Finans faaliyetlerinden alacaklar (uzun vadeli)
bilanco|y:Non Current Accounts Receivable;i:1BB;r:1L|Diğer alacaklar (uzun vadeli)
bilanco|r:1J|Esas faaliyetlerden alacaklar (uzun vadeli)
bilanco|r:1K|İlişkili taraflardan alacaklar (uzun vadeli)
bilanco|r:1P|Gelecek yıllara ait giderler ve gelir tahakkukları
bilanco|i:1BBA|Müşteri sözleşmelerinden doğan varlıklar (uzun vadeli)
bilanco|i:1BE|Canlı varlıklar (uzun vadeli)
bilanco|i:1BFA|Stoklar (uzun vadeli)
bilanco|y:Non Current Prepaid Assets|Peşin ödenen giderler (uzun vadeli)
bilanco|y:Non Current Deferred Assets|Ertelenmiş varlıklar (uzun vadeli)
bilanco|y:Non Current Deferred Taxes Assets;s:DeferredIncomeTaxAssetsNet;i:1BJ;k:1ARB;a:1ACV|Ertelenmiş vergi varlığı
bilanco|y:Defined Pension Benefit|Emeklilik planı varlıkları
bilanco|y:Other Non Current Assets;s:OtherAssetsNoncurrent;i:1BK;r:1R|Diğer duran varlıklar
bilanco|y:Total Liabilities Net Minority Interest;s:Liabilities|Toplam yükümlülükler
bilanco|y:Current Liabilities;s:LiabilitiesCurrent;i:2A;r:2I|Kısa vadeli yükümlülükler
bilanco|y:Current Debt And Capital Lease Obligation|Kısa vadeli borç ve kiralama
bilanco|y:Current Debt;s:DebtCurrent;i:2AA;r:2A|Kısa vadeli finansal borçlar
bilanco|s:LongTermDebtCurrent|Uzun vadeli borcun bu yıl ödenecek kısmı
bilanco|y:Other Current Borrowings;s:ShortTermBorrowings|Diğer kısa vadeli borçlanmalar
bilanco|y:Commercial Paper;s:CommercialPaper|Finansman bonoları
bilanco|y:Current Capital Lease Obligation;s:OperatingLeaseLiabilityCurrent|Kiralama yükümlülükleri (kısa vadeli)
bilanco|i:2AAG|Diğer finansal yükümlülükler
bilanco|y:Payables And Accrued Expenses;s:AccountsPayableAndAccruedLiabilitiesCurrent|Borçlar ve gider tahakkukları
bilanco|y:Payables|Ticari ve diğer borçlar
bilanco|y:Accounts Payable;s:AccountsPayableCurrent;i:2AAGAA|Ticari borçlar
bilanco|y:Other Payable;i:2AAGAB;r:2D|Diğer borçlar
bilanco|y:Total Tax Payable|Ödenecek vergiler
bilanco|y:Income Tax Payable;s:AccruedIncomeTaxesCurrent;i:2AAGD|Dönem kârı vergi yükümlülüğü
bilanco|y:Current Accrued Expenses;s:AccruedLiabilitiesCurrent|Gider tahakkukları
bilanco|s:EmployeeRelatedLiabilitiesCurrent|Çalışanlara borçlar
bilanco|i:2AAGB|Finans faaliyetlerinden borçlar
bilanco|i:2AAGC|Devlet teşvik ve yardımları
bilanco|i:2AAGAC|Müşteri sözleşmelerinden doğan yükümlülükler
bilanco|y:Current Deferred Liabilities|Ertelenmiş yükümlülükler (kısa vadeli)
bilanco|y:Current Deferred Revenue;s:ContractWithCustomerLiabilityCurrent;i:2AAGCA|Ertelenmiş gelirler
bilanco|y:Current Provisions;i:2AAGE|Borç karşılıkları
bilanco|y:Pensionand Other Post Retirement Benefit Plans Current|Emeklilik yükümlülükleri (kısa vadeli)
bilanco|y:Other Current Liabilities;s:OtherLiabilitiesCurrent;i:2AAGF;r:2H|Diğer kısa vadeli yükümlülükler
bilanco|i:2AAGG|Kısa vadeli yükümlülükler ara toplamı
bilanco|i:2AAGH|Satış amaçlı varlıklara ilişkin yükümlülükler
bilanco|r:2B|Esas faaliyetlerden borçlar
bilanco|r:2C|İlişkili taraflara borçlar
bilanco|r:2E|Sigortacılık teknik karşılıkları
bilanco|r:2F|Ödenecek vergi ve benzeri yükümlülükler
bilanco|r:2FH|Diğer risklere ilişkin karşılıklar
bilanco|r:2G|Gelecek aylara ait gelirler ve gider tahakkukları
bilanco|s:Deposits;k:2A|Mevduat
bilanco|y:Total Non Current Liabilities Net Minority Interest;s:LiabilitiesNoncurrent;i:2B;r:2MDZ|Uzun vadeli yükümlülükler
bilanco|y:Long Term Debt And Capital Lease Obligation|Uzun vadeli borç ve kiralama
bilanco|y:Long Term Debt;s:LongTermDebtNoncurrent,LongTermDebt,LongTermDebtAndCapitalLeaseObligations;i:2BA;r:2J|Uzun vadeli finansal borçlar
bilanco|y:Long Term Capital Lease Obligation;s:OperatingLeaseLiabilityNoncurrent|Kiralama yükümlülükleri (uzun vadeli)
bilanco|i:2BB|Diğer finansal yükümlülükler (uzun vadeli)
bilanco|i:2BBA|Ticari borçlar (uzun vadeli)
bilanco|y:Tradeand Other Payables Non Current;i:2BBB;r:2M|Diğer borçlar (uzun vadeli)
bilanco|i:2BBBA|Müşteri sözleşmelerinden doğan yükümlülükler (uzun vadeli)
bilanco|i:2BC|Finans faaliyetlerinden borçlar (uzun vadeli)
bilanco|i:2BD|Devlet teşvik ve yardımları (uzun vadeli)
bilanco|y:Non Current Deferred Liabilities|Ertelenmiş yükümlülükler (uzun vadeli)
bilanco|y:Non Current Deferred Revenue;s:ContractWithCustomerLiabilityNoncurrent;i:2BDA|Ertelenmiş gelirler (uzun vadeli)
bilanco|y:Non Current Deferred Taxes Liabilities;s:DeferredIncomeTaxLiabilitiesNet;i:2BG;k:2MB|Ertelenmiş vergi yükümlülüğü
bilanco|y:Long Term Provisions;i:2BE|Uzun vadeli karşılıklar
bilanco|i:2BF|Çalışanlara sağlanan faydalara ilişkin karşılıklar
bilanco|y:Employee Benefits;k:2LC;a:2ABA|Çalışan hakları yükümlülükleri
bilanco|y:Non Current Pension And Other Postretirement Benefit Plans;s:PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent|Emeklilik yükümlülükleri (uzun vadeli)
bilanco|y:Derivative Product Liabilities|Türev yükümlülükleri
bilanco|y:Preferred Securities Outside Stock Equity|Özkaynak dışı imtiyazlı menkul kıymetler
bilanco|r:2K|Esas faaliyetlerden borçlar (uzun vadeli)
bilanco|r:2L|İlişkili taraflara borçlar (uzun vadeli)
bilanco|r:2MD|Sigortacılık teknik karşılıkları (uzun vadeli)
bilanco|r:2MDM|Diğer risklere ilişkin karşılıklar (uzun vadeli)
bilanco|y:Other Non Current Liabilities;s:OtherLiabilitiesNoncurrent;i:2BH;r:2MDU|Diğer uzun vadeli yükümlülükler
bilanco|y:Total Equity Gross Minority Interest;s:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest;i:2N|Özkaynaklar (azınlık payı dahil)
bilanco|y:Stockholders Equity;s:StockholdersEquity;i:2O;k:2O;a:2O;r:2O|Özkaynaklar
bilanco|y:Common Stock Equity|Adi hisse özkaynağı
bilanco|y:Preferred Stock Equity|İmtiyazlı hisse özkaynağı
bilanco|y:Capital Stock|Sermaye (adi ve imtiyazlı)
bilanco|y:Common Stock;s:CommonStockValue|Adi hisse sermayesi
bilanco|y:Preferred Stock;s:PreferredStockValue|İmtiyazlı hisse sermayesi
bilanco|i:2OA;k:2OA;a:2NA;r:2MEA|Ödenmiş sermaye
bilanco|s:CommonStocksIncludingAdditionalPaidInCapital|Adi hisse sermayesi ve ihraç primleri
bilanco|y:Additional Paid In Capital;s:AdditionalPaidInCapital,AdditionalPaidInCapitalCommonStock;i:2OCA;k:2OC;a:2NAB|Hisse ihraç primleri
bilanco|i:2OC|Karşılıklı iştirak sermayesi düzeltmesi
bilanco|i:2OCB|Değer artış fonları
bilanco|i:2OCC|Yabancı para çevrim farkları
bilanco|i:2OCD|Kârdan ayrılan kısıtlanmış yedekler
bilanco|y:Retained Earnings;s:RetainedEarningsAccumulatedDeficit;i:2OCE;k:2OU;a:2NAS;r:2MET|Geçmiş yıllar kârları (zararları)
bilanco|r:2MEV|Geçmiş yıllar zararları
bilanco|i:2OCF;k:2OV;a:2NAT;r:2MEZ|Dönem net kârı (zararı)
bilanco|r:2MEF;k:2OB;a:2NAA|Sermaye yedekleri
bilanco|r:2MEL;k:2OM;a:2NAL|Kâr yedekleri
bilanco|y:Treasury Stock;s:TreasuryStockValue,TreasuryStockCommonValue|Geri alınmış hisseler
bilanco|y:Gains Losses Not Affecting Retained Earnings;s:AccumulatedOtherComprehensiveIncomeLossNetOfTax|Birikmiş diğer kapsamlı gelir
bilanco|y:Unrealized Gain Loss|Gerçekleşmemiş kazanç (kayıp)
bilanco|y:Other Equity Adjustments|Diğer özkaynak düzeltmeleri
bilanco|y:Other Equity Interest;i:2OD|Diğer özkaynak kalemleri
bilanco|y:Minority Interest;s:MinorityInterest;i:2ODA;k:2OVA|Azınlık payları
bilanco|s:LiabilitiesAndStockholdersEquity;i:2ODB;k:2Z;a:2Z;r:2Z|Toplam kaynaklar
bilanco|y:Total Debt|Toplam borç
bilanco|y:Net Debt|Net borç
bilanco|y:Capital Lease Obligations|Kiralama yükümlülükleri toplamı
bilanco|y:Working Capital|İşletme sermayesi
bilanco|y:Invested Capital|Yatırılan sermaye
bilanco|y:Total Capitalization|Özkaynak ve uzun vadeli borç toplamı
bilanco|y:Tangible Book Value|Maddi defter değeri
bilanco|y:Net Tangible Assets|Net maddi varlıklar
bilanco|i:4BE|Net yabancı para pozisyonu
bilanco|i:4BEA|Parasal net yabancı para pozisyonu
bilanco|i:4BEB|Net yabancı para pozisyonu (korunma dahil)
bilanco|y:Ordinary Shares Number;s:CommonStockSharesOutstanding|Dolaşımdaki pay sayısı|p
bilanco|y:Share Issued;s:CommonStockSharesIssued|Çıkarılmış pay sayısı|p
bilanco|y:Treasury Shares Number;s:TreasuryStockCommonShares|Geri alınmış pay sayısı|p
bilanco|y:Preferred Shares Number|İmtiyazlı pay sayısı|p
gelir|a:3A|Kâr payı gelirleri
gelir|a:3AA|Kredilerden alınan kâr payları
gelir|a:3AAA|Zorunlu karşılıklardan alınan gelirler
gelir|a:3AAC|Para piyasası işlemlerinden alınan gelirler
gelir|a:3AAD|Menkul değerlerden alınan gelirler
gelir|a:3AAJ|Diğer kâr payı gelirleri
gelir|a:3AAK|Kâr payı giderleri
gelir|a:3AAL|Katılma hesaplarına verilen kâr payları
gelir|a:3AAM|Kullanılan kredilere verilen kâr payları
gelir|a:3AAN|Para piyasası işlemlerine verilen kâr payları
gelir|a:3AAO|İhraç edilen menkul kıymetlere verilen kâr payları
gelir|a:3AAP|Diğer kâr payı giderleri
gelir|a:3AAR|Net kâr payı geliri (gideri)
bilanco|a:2A|Toplanan fonlar
bilanco|k:1A;a:1A|Nakit değerler ve merkez bankası
bilanco|k:1AA;a:1AA|Gerçeğe uygun değerle ölçülen finansal varlıklar
bilanco|k:1AAA|Alım satım amaçlı finansal varlıklar
bilanco|k:1AAB|Alım satım: devlet borçlanma senetleri
bilanco|k:1AAC|Alım satım: hisse senetleri
bilanco|k:1AAD|Alım satım: türev varlıklar
bilanco|k:1AAE|Alım satım: diğer menkul değerler
bilanco|k:1AB|Gerçeğe uygun değerle sınıflanan varlıklar
bilanco|k:1ABA|Gerçeğe uygun değer: devlet borçlanma senetleri
bilanco|k:1ABB|Gerçeğe uygun değer: hisse senetleri
bilanco|k:1ABC|Gerçeğe uygun değer: krediler
bilanco|k:1ABD|Gerçeğe uygun değer: diğer menkul değerler
bilanco|k:1AC;a:1AB|Bankalar
bilanco|k:1AD|Para piyasalarından alacaklar
bilanco|k:1ADA|Bankalararası para piyasasından alacaklar
bilanco|k:1ADB|Takasbank piyasasından alacaklar
bilanco|k:1ADC|Ters repo alacakları
bilanco|k:1AE;a:1ABB|Satılmaya hazır finansal varlıklar
bilanco|k:1AEA|Satılmaya hazır: hisse senetleri
bilanco|k:1AEB|Satılmaya hazır: devlet borçlanma senetleri
bilanco|k:1AEC|Satılmaya hazır: diğer menkul değerler
bilanco|k:1AF;a:1ABF|Krediler toplamı
bilanco|k:1AFA|Canlı krediler
bilanco|k:1AFB|Bankanın risk grubuna verilen krediler
bilanco|k:1AFC|Diğer krediler
bilanco|k:1AFD;a:1ABJ|Takipteki krediler
bilanco|k:1AFE;a:1ABK|Özel karşılıklar
bilanco|k:1AG|Faktoring alacakları
bilanco|k:1AH;a:1ABL|Vadeye kadar tutulacak yatırımlar
bilanco|k:1AHA|Vadeye kadar: devlet borçlanma senetleri
bilanco|k:1AHB|Vadeye kadar: diğer menkul değerler
bilanco|k:1AI;a:1ABM|İştirakler
bilanco|k:1AIA|İştirakler: özkaynak yöntemiyle
bilanco|k:1AIB|İştirakler: konsolide edilmeyenler
bilanco|k:1AIC|Mali iştirakler
bilanco|k:1AID|Mali olmayan iştirakler
bilanco|k:1AJ;a:1ABS|Bağlı ortaklıklar
bilanco|k:1AJA|Konsolide edilmeyen mali ortaklıklar
bilanco|k:1AJB|Konsolide edilmeyen mali olmayan ortaklıklar
bilanco|k:1AK;a:1AC|İş ortaklıkları
bilanco|k:1AKA|İş ortaklıkları: özkaynak yöntemiyle
bilanco|k:1AKB|İş ortaklıkları: konsolide edilmeyenler
bilanco|k:1AKC|Mali iş ortaklıkları
bilanco|k:1AKD|Mali olmayan iş ortaklıkları
bilanco|k:1AL;a:1ACE|Kiralama işlemlerinden alacaklar
bilanco|k:1ALA|Finansal kiralama alacakları
bilanco|k:1ALB|Faaliyet kiralaması alacakları
bilanco|k:1ALC|Diğer kiralama alacakları
bilanco|k:1ALD|Kazanılmamış kiralama gelirleri
bilanco|k:1AM|Riskten korunma amaçlı türev varlıklar
bilanco|k:1AMA|Türev varlıklar: gerçeğe uygun değer riski
bilanco|k:1AMB|Türev varlıklar: nakit akış riski
bilanco|k:1AMC|Türev varlıklar: yurt dışı net yatırım riski
bilanco|k:1AN;a:1ACN|Maddi duran varlıklar
bilanco|k:1AO;a:1ACO|Maddi olmayan duran varlıklar
bilanco|k:1AOB|Diğer maddi olmayan varlıklar
bilanco|k:1AR;a:1ACT|Vergi varlığı
bilanco|k:1ARA;a:1ACU|Cari vergi varlığı
bilanco|k:1AS;a:1ACY|Satış ve durdurulan faaliyet amaçlı duran varlıklar
bilanco|k:1ASA|Satış amaçlı duran varlıklar
bilanco|k:1ASB|Durdurulan faaliyetlere ilişkin duran varlıklar
bilanco|k:1AT;a:1ADB|Diğer aktifler
bilanco|k:2AA|Bankanın risk grubunun mevduatı
bilanco|k:2AB|Diğer mevduat
bilanco|k:2B;a:2AAB|Alım satım amaçlı türev borçlar
bilanco|k:2C;a:2AAC|Alınan krediler
bilanco|k:2D;a:2AAD|Para piyasalarına borçlar
bilanco|k:2DA|Bankalararası para piyasasına borçlar
bilanco|k:2DB|Takasbank piyasasına borçlar
bilanco|k:2DC|Repo ile sağlanan fonlar
bilanco|k:2E;a:2AAE|İhraç edilen menkul kıymetler
bilanco|k:2EA|Bonolar
bilanco|k:2EB|Varlığa dayalı menkul kıymetler
bilanco|k:2EC|Tahviller
bilanco|k:2F|Fonlar
bilanco|k:2FA|Müstakriz fonları
bilanco|k:2FB|Diğer fonlar
bilanco|k:2G;a:2AAF|Muhtelif borçlar
bilanco|k:2H|Diğer yabancı kaynaklar
bilanco|k:2I|Faktoring borçları
bilanco|k:2J;a:2AAH|Kiralama işlemlerinden borçlar
bilanco|k:2JA|Finansal kiralama borçları
bilanco|k:2JB|Faaliyet kiralaması borçları
bilanco|k:2JC|Diğer kiralama borçları
bilanco|k:2JD|Ertelenmiş finansal kiralama giderleri
bilanco|k:2K|Riskten korunma amaçlı türev borçlar
bilanco|k:2KA|Türev borçlar: gerçeğe uygun değer riski
bilanco|k:2KB|Türev borçlar: nakit akış riski
bilanco|k:2KC|Türev borçlar: yurt dışı net yatırım riski
bilanco|k:2L;a:2AAR|Karşılıklar
bilanco|k:2LA;a:2AAS|Genel karşılıklar
bilanco|k:2LB|Yeniden yapılanma karşılığı
bilanco|k:2LD|Sigorta teknik karşılıkları
bilanco|k:2LE;a:2ABC|Diğer karşılıklar
bilanco|k:2M;a:2ABD|Vergi borcu
bilanco|k:2MA;a:2ABE|Cari vergi borcu
bilanco|k:2N;a:2ABG|Satış ve durdurulan faaliyet amaçlı varlık borçları
bilanco|k:2NA|Satış amaçlı varlıklara ilişkin yükümlülükler
bilanco|k:2NB|Durdurulan faaliyetlere ilişkin borçlar
bilanco|k:2NBA;a:2ABJ|Sermaye benzeri krediler
bilanco|k:2OD|Hisse iptal kârları
bilanco|k:2OE;a:2NAD|Menkul değerler değerleme farkları
bilanco|k:2OF;a:2NAE|Maddi duran varlık yeniden değerleme farkları
bilanco|k:2OG|Maddi olmayan varlık yeniden değerleme farkları
bilanco|k:2OH|Yatırım amaçlı gayrimenkul yeniden değerleme farkları
bilanco|k:2OI|İştirak ve ortaklıklardan bedelsiz hisseler
bilanco|k:2OJ|Riskten korunma fonları
bilanco|k:2OK|Satış amaçlı duran varlık değerleme farkları
bilanco|k:2OL;a:2NAK|Diğer sermaye yedekleri
bilanco|k:2ON;a:2NAM|Yasal yedekler
bilanco|k:2OO|Statü yedekleri
bilanco|k:2OP;a:2NAO|Olağanüstü yedekler
bilanco|k:2OR;a:2NAP|Diğer kâr yedekleri
bilanco|k:2OT;a:2NAR|Kâr veya zarar
nakit|y:Operating Cash Flow;s:NetCashProvidedByUsedInOperatingActivities;i:4C|İşletme faaliyetlerinden nakit
nakit|y:Cash Flow From Continuing Operating Activities;s:NetCashProvidedByUsedInOperatingActivitiesContinuingOperations|Sürdürülen işletme faaliyetlerinden nakit
nakit|y:Net Income From Continuing Operations;s:ProfitLoss,NetIncomeLoss|Net kâr (nakit akışı başlangıcı)
nakit|i:4CA|Düzeltme öncesi kâr
nakit|i:4CAA|Düzeltmeler
nakit|y:Depreciation Amortization Depletion;s:DepreciationDepletionAndAmortization,DepreciationAmortizationAndAccretionNet;i:4CAB|Amortisman ve itfa payları
nakit|y:Depreciation And Amortization|Amortisman ve itfa
nakit|y:Depreciation;s:Depreciation|Amortisman
nakit|y:Stock Based Compensation;s:ShareBasedCompensation|Hisse bazlı ödemeler
nakit|y:Deferred Tax|Ertelenmiş vergi
nakit|y:Deferred Income Tax;s:DeferredIncomeTaxExpenseBenefit,DeferredIncomeTaxesAndTaxCredits|Ertelenmiş gelir vergisi
nakit|y:Provisionand Write Offof Assets;i:4CAC|Karşılıklardaki değişim
nakit|y:Operating Gains Losses|Nakit dışı kazanç ve kayıplar
nakit|y:Gain Loss On Investment Securities|Yatırım amaçlı menkul kıymet kazancı (kaybı)
nakit|y:Gain Loss On Sale Of Business|İş kolu satış kazancı (kaybı)
nakit|y:Gain Loss On Sale Of PPE|Maddi duran varlık satış kazancı (kaybı)
nakit|y:Net Foreign Currency Exchange Gain Loss|Net kur farkı kazancı (kaybı)
nakit|y:Earnings Losses From Equity Investments|Özkaynak yatırımlarından kazanç (kayıp)
nakit|y:Other Non Cash Items;s:OtherNoncashIncomeExpense|Diğer nakit dışı kalemler
nakit|i:4CAD|Diğer gelir ve gider düzeltmeleri
nakit|i:4CAE|İşletme sermayesi değişimi öncesi faaliyet kârı
nakit|y:Change In Working Capital;s:IncreaseDecreaseInOperatingCapital;i:4CAF|İşletme sermayesindeki değişim
nakit|y:Change In Receivables|Alacaklardaki değişim
nakit|y:Changes In Account Receivables;s:IncreaseDecreaseInAccountsReceivable|Ticari alacaklardaki değişim
nakit|y:Change In Inventory;s:IncreaseDecreaseInInventories|Stoklardaki değişim
nakit|y:Change In Payables And Accrued Expense|Borç ve gider tahakkuklarındaki değişim
nakit|y:Change In Payable|Borçlardaki değişim
nakit|y:Change In Account Payable;s:IncreaseDecreaseInAccountsPayable|Ticari borçlardaki değişim
nakit|s:IncreaseDecreaseInContractWithCustomerLiability|Ertelenmiş gelirlerdeki değişim
nakit|y:Change In Other Current Assets;s:IncreaseDecreaseInOtherOperatingAssets|Diğer dönen varlıklardaki değişim
nakit|y:Change In Other Current Liabilities;s:IncreaseDecreaseInOtherOperatingLiabilities|Diğer kısa vadeli yükümlülüklerdeki değişim
nakit|y:Change In Other Working Capital|Diğer işletme sermayesindeki değişim
nakit|i:4CAG|Esas faaliyetle ilgili oluşan nakit
nakit|i:4CAH|Diğer işletme faaliyetlerinden nakit
nakit|y:Interest Paid Cfo|Ödenen faiz (işletme)
nakit|y:Interest Received Cfo|Alınan faiz (işletme)
nakit|y:Dividend Received Cfo|Alınan temettü (işletme)
nakit|y:Taxes Refund Paid|Ödenen (iade alınan) vergi
nakit|y:Cash Flowsfromusedin Operating Activities Direct|İşletme nakdi (doğrudan yöntem)
nakit|y:Classesof Cash Receiptsfrom Operating Activities|İşletmeden nakit girişleri
nakit|y:Other Cash Receiptsfrom Operating Activities|İşletmeden diğer nakit girişleri
nakit|y:Classesof Cash Payments|İşletmeden nakit çıkışları
nakit|y:Other Cash Paymentsfrom Operating Activities|İşletmeden diğer nakit çıkışları
nakit|y:Paymentson Behalfof Employees|Çalışanlara yapılan ödemeler
nakit|y:Cash From Discontinued Operating Activities|Durdurulan işletme faaliyetlerinden nakit
nakit|y:Investing Cash Flow;s:NetCashProvidedByUsedInInvestingActivities;i:4CAK|Yatırım faaliyetlerinden nakit
nakit|y:Cash Flow From Continuing Investing Activities|Sürdürülen yatırım faaliyetlerinden nakit
nakit|y:Capital Expenditure;i:4CAI|Yatırım harcamaları
nakit|y:Net PPE Purchase And Sale|Maddi duran varlık alım satımı (net)
nakit|y:Purchase Of PPE;s:PaymentsToAcquirePropertyPlantAndEquipment|Maddi duran varlık alımı
nakit|y:Sale Of PPE;s:ProceedsFromSaleOfPropertyPlantAndEquipment|Maddi duran varlık satışı
nakit|y:Net Intangibles Purchase And Sale|Maddi olmayan varlık alım satımı (net)
nakit|y:Purchase Of Intangibles;s:PaymentsToAcquireIntangibleAssets|Maddi olmayan varlık alımı
nakit|y:Sale Of Intangibles|Maddi olmayan varlık satışı
nakit|y:Net Business Purchase And Sale|Şirket alım satımı (net)
nakit|y:Purchase Of Business;s:PaymentsToAcquireBusinessesNetOfCashAcquired|Şirket satın alma
nakit|y:Sale Of Business;s:ProceedsFromDivestitureOfBusinesses|Şirket satışı
nakit|y:Net Investment Purchase And Sale|Finansal yatırım alım satımı (net)
nakit|y:Purchase Of Investment;s:PaymentsToAcquireInvestments,PaymentsToAcquireAvailableForSaleSecuritiesDebt|Finansal yatırım alımı
nakit|y:Sale Of Investment;s:ProceedsFromSaleMaturityAndCollectionsOfInvestments,ProceedsFromSaleOfAvailableForSaleSecuritiesDebt|Finansal yatırım satışı
nakit|s:ProceedsFromMaturitiesPrepaymentsAndCallsOfAvailableForSaleSecurities|Vadesi gelen menkul kıymetler
nakit|y:Interest Received Cfi|Alınan faiz (yatırım)
nakit|y:Net Other Investing Changes;s:PaymentsForProceedsFromOtherInvestingActivities;i:4CAJ|Diğer yatırım faaliyetlerinden nakit
nakit|y:Cash From Discontinued Investing Activities|Durdurulan yatırım faaliyetlerinden nakit
nakit|y:Free Cash Flow|Serbest nakit akışı
nakit|i:4CB|Serbest nakit akımı (İş Yatırım tanımı: bütün yatırım faaliyeti)
nakit|y:Financing Cash Flow;s:NetCashProvidedByUsedInFinancingActivities;i:4CBE|Finansman faaliyetlerinden nakit
nakit|y:Cash Flow From Continuing Financing Activities|Sürdürülen finansman faaliyetlerinden nakit
nakit|y:Net Issuance Payments Of Debt;i:4CBA|Finansal borçlardaki değişim
nakit|y:Issuance Of Debt|Borçlanma
nakit|y:Repayment Of Debt;s:RepaymentsOfDebt|Borç geri ödemesi
nakit|y:Net Long Term Debt Issuance|Uzun vadeli borçlanma (net)
nakit|y:Long Term Debt Issuance;s:ProceedsFromIssuanceOfLongTermDebt|Uzun vadeli borçlanma
nakit|y:Long Term Debt Payments;s:RepaymentsOfLongTermDebt|Uzun vadeli borç geri ödemesi
nakit|y:Net Short Term Debt Issuance;s:ProceedsFromRepaymentsOfShortTermDebt,ProceedsFromRepaymentsOfCommercialPaper|Kısa vadeli borçlanma (net)
nakit|y:Net Common Stock Issuance|Adi hisse ihracı (net)
nakit|y:Issuance Of Capital Stock;i:4CBC|Sermaye artırımı
nakit|y:Common Stock Issuance;s:ProceedsFromIssuanceOfCommonStock|Adi hisse ihracı
nakit|y:Repurchase Of Capital Stock|Hisse geri alımı (toplam)
nakit|y:Common Stock Payments;s:PaymentsForRepurchaseOfCommonStock|Adi hisse geri alımı
nakit|y:Net Preferred Stock Issuance|İmtiyazlı hisse ihracı (net)
nakit|y:Preferred Stock Issuance|İmtiyazlı hisse ihracı
nakit|y:Preferred Stock Payments|İmtiyazlı hisse geri alımı
nakit|s:PaymentsRelatedToTaxWithholdingForShareBasedCompensation|Hisse bazlı ödeme vergi kesintisi
nakit|y:Cash Dividends Paid;s:PaymentsOfDividends;i:4CBB|Temettü ödemeleri
nakit|y:Common Stock Dividend Paid;s:PaymentsOfDividendsCommonStock|Adi hisse temettü ödemesi
nakit|y:Interest Paid Cff|Ödenen faiz (finansman)
nakit|y:Net Other Financing Charges;s:ProceedsFromPaymentsForOtherFinancingActivities;i:4CBD|Diğer finansman faaliyetlerinden nakit
nakit|y:Cash From Discontinued Financing Activities|Durdurulan finansman faaliyetlerinden nakit
nakit|i:4CBF|Kur etkisi öncesi nakit değişimi
nakit|y:Effect Of Exchange Rate Changes;s:EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents,EffectOfExchangeRateOnCashAndCashEquivalents;i:4CBG|Kur değişiminin nakde etkisi
nakit|i:4CBH|Diğer nakit girişi (çıkışı)
nakit|i:4CBJ|Diğer nakit ve benzerlerindeki artış
nakit|y:Changes In Cash;s:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect,CashAndCashEquivalentsPeriodIncreaseDecrease;i:4CBI|Nakit ve benzerlerindeki değişim
nakit|y:Other Cash Adjustment Outside Changein Cash|Nakit değişimi dışındaki düzeltmeler
nakit|y:Beginning Cash Position;i:4CBK|Dönem başı nakit
nakit|y:End Cash Position;i:4CBL|Dönem sonu nakit
nakit|y:Interest Paid Supplemental Data;s:InterestPaidNet|Ödenen faiz (ek bilgi)
nakit|y:Income Tax Paid Supplemental Data;s:IncomeTaxesPaidNet,IncomeTaxesPaid|Ödenen gelir vergisi (ek bilgi)
"""


def _parse() -> dict[str, list[Item]]:
    out: dict[str, list[Item]] = {}
    for line in _CATALOG.splitlines():
        table, sources, title, *kind = line.split("|")
        for part in sources.split(";"):
            source, keys = part.split(":", 1)
            # Yahoo adlarında virgül yok; yalnız SEC'te birden çok etiket var.
            out.setdefault(source, []).append(
                Item(TABLES[table], tuple(keys.split(",")), title, KINDS[kind[0] if kind else ""]))
    for source in ("i", "k", "r", "a"):  # İş Yatırım: kaynağın kendi sırası kod sırasıdır
        out[source].sort(key=lambda item: item.keys[0])
    return out


ITEMS = _parse()
TITLES = {item.title for items in ITEMS.values() for item in items}
KIND_OF = {(item.table, item.title): item.kind for items in ITEMS.values() for item in items}
