package vn.lynveris.lynveris

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LinkExtractorTest {
    private fun links(text: String) = LinkExtractor.extract(text)

    @Test
    fun findsLinksInRealLookingScamMessages() {
        assertEquals(
            listOf("https://vietcombank-xacminh.top/dang-nhap"),
            links("[VCB] Tai khoan cua quy khach bi khoa. Xac minh tai https://vietcombank-xacminh.top/dang-nhap."),
        )
        assertEquals(
            listOf("https://shopee-vn.com/qua-tang"),
            links("Chúc mừng bạn trúng thưởng! Vào shopee-vn.com/qua-tang, nhận quà nhé!"),
        )
        assertEquals(listOf("https://www.vcb-hotro.com"), links("Liên hệ www.vcb-hotro.com"))
    }

    @Test
    fun readsLinksWrittenToDodgeFilters() {
        assertEquals(listOf("https://vcb-xacminh.top/login"), links("Vào hxxps://vcb-xacminh[.]top/login ngay"))
        assertEquals(listOf("https://vietcombank-vn.com"), links("vietcombank-vn(.)com"))
        assertEquals(listOf("https://vietcombank-vn.com"), links("vietcom​bank-vn.com"))
        assertEquals(
            listOf("https://vietcombank.com.vn.xacminh.top"),
            links("vietcombank。com。vn。xacminh.top"),
        )
    }

    @Test
    fun ignoresWordsThatOnlyLookLikeAddresses() {
        assertTrue(links("chào cả nhà, tối nay con về ăn cơm").isEmpty())
        assertTrue(links("Ở TP.HCM giá 1.500.000 đồng, v.v.").isEmpty())
        assertTrue(links("Gửi về abc@gmail.com nhé").isEmpty())
        assertTrue(links("Mã xác thực của bạn là 552114. Không chia sẻ mã này.").isEmpty())
        assertTrue(links("file báo cáo.docx gửi kèm").isEmpty())
    }

    @Test
    fun keepsThePartsOfALinkAndDropsTheSentenceAroundIt() {
        assertEquals(
            listOf("https://example.com/a_(b)?x=%252f"),
            links("Xem https://example.com/a_(b)?x=%252f"),
        )
        assertEquals(listOf("https://tiki.vn/sale"), links("(xem https://tiki.vn/sale)"))
        assertEquals(listOf("https://shopee.vn"), links("Vào https://shopee.vn, nhận quà nhé"))
        assertEquals(listOf("https://zalo.me/g/abc"), links("Tham gia nhóm: “https://zalo.me/g/abc”!"))
    }

    @Test
    fun deduplicatesAndLimits() {
        assertEquals(1, links("https://abc.top https://abc.top abc.top/x").count { it == "https://abc.top" })
        val many = (1..9).joinToString(" ") { "https://site$it.top" }
        assertEquals(3, LinkExtractor.extract(many, 3).size)
    }

    @Test
    fun hostOfReadsTheRealHost() {
        assertEquals("evil.example", LinkExtractor.hostOf("https://google.com@evil.example/login"))
        assertEquals("abc.top", LinkExtractor.hostOf("https://ABC.top:8080/x?y=1"))
        assertEquals("evil.top", LinkExtractor.hostOf("https://evil.top\\@vietcombank.com.vn/"))
        assertEquals("", LinkExtractor.hostOf("không phải link"))
    }
}
