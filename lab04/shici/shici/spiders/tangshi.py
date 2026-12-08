import scrapy
from shici.items import ShiciItem


class TangshiSpider(scrapy.Spider):
    name = "tangshi"
    allowed_domains = ["www.bspider.top"]
    start_urls = ["http://www.bspider.top/gushiwen/ts"]

    def parse(self, response):
        rows = response.xpath("//div[@class='typecont']/span")[:10]
        for row in rows:
            item = ShiciItem()
            item["name"] = row.xpath("a/text()").get()
            author = row.xpath("text()").get()
            if author is not None:
                author = author.replace("(", "").replace(")", "")
            item["author"] = author

            # ① 获取当前诗词的href，按教材方式补全站点域名。
            url = row.xpath("a/@href").get()
            url = "http://www.bspider.top" + url

            # ② 这里输出Request，暂时不输出缺少正文的Item。
            yield scrapy.Request(
                url,
                meta={"kk": item},
                callback=self.parse_detail,
            )

    def parse_detail(self, response):
        # ③ 取回这条详情请求携带的Item。
        item = response.meta["kk"]

        # ④ 使用string(...)提取contson容器的完整正文。
        content = response.xpath("string(//div[@class='contson'])").get()
        if content is not None:
            content = content.replace("\n", "").replace(" ", "")
            item["content"] = content

        # ⑤ 三个字段在这里合并完成，再交给Scrapy。
        yield item
