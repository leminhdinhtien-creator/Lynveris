import 'package:flutter_test/flutter_test.dart';
import 'package:lynveris/url_input.dart';

void main() {
  test('extracts locally and preserves encoding and URL punctuation', () {
    final urls = extractUrls(
      'Xem https://example.com/a_(b)?x=%252f và https://bücher.de.',
    );
    expect(urls, ['https://example.com/a_(b)?x=%252f', 'https://bücher.de.']);
  });
  test('does not silently rewrite terminal punctuation in an entered URL', () {
    const original = 'https://example.org/path)?token=abc!';
    expect(extractUrls(original), [original]);
  });
  test('deduplicates and rejects message without links', () {
    expect(extractUrls('chào cả nhà'), isEmpty);
    expect(extractUrls('https://example.com https://example.com').length, 1);
  });
  test('finds addresses typed without http://', () {
    expect(extractUrls('shopee.vn'), ['https://shopee.vn']);
    expect(extractUrls('www.vcb-hotro.com'), ['https://www.vcb-hotro.com']);
    expect(extractUrls('Vào shopee-vn.com/qua-tang, nhận quà nhé!'), [
      'https://shopee-vn.com/qua-tang',
    ]);
    expect(extractUrls('vietcombạnk.com'), ['https://vietcombạnk.com']);
  });
  test('ignores e-mails, numbers and abbreviations', () {
    expect(extractUrls('Gửi về abc@gmail.com nhé'), isEmpty);
    expect(extractUrls('Ở TP.HCM giá 1.500.000 đồng, v.v.'), isEmpty);
  });
  test('does not add a bare copy of a link that has http://', () {
    expect(extractUrls('Vào https://shopee.vn, nhận quà nhé'), [
      'https://shopee.vn,',
    ]);
  });
  test('reads links written to dodge filters', () {
    expect(extractUrls('Vào hxxps://vcb-xacminh[.]top/login ngay'), [
      'https://vcb-xacminh.top/login',
    ]);
    expect(extractUrls('vietcombank-vn(.)com'), ['https://vietcombank-vn.com']);
    expect(extractUrls('vietcom\u200bbank-vn.com'), [
      'https://vietcombank-vn.com',
    ]);
    expect(extractUrls('vietcombank。com。vn。xacminh.top'), [
      'https://vietcombank.com.vn.xacminh.top',
    ]);
  });
  test('offers the domain of a non-mail-provider e-mail', () {
    expect(extractUrls('Liên hệ hotro@vietcombank-hotro.com ngay'), [
      'hotro@vietcombank-hotro.com',
    ]);
    expect(extractUrls('Gửi về abc@gmail.com hoặc x@yahoo.com.vn'), isEmpty);
    expect(displayHost('hotro@vietcombank-hotro.com'), 'vietcombank-hotro.com');
    expect(displayHost('https://shopee.vn/a'), 'shopee.vn');
  });
  test('keeps userinfo for API host analysis', () {
    expect(
      extractUrls('https://google.com@evil.example/login').single,
      'https://google.com@evil.example/login',
    );
  });
}
