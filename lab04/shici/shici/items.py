import scrapy


class ShiciItem(scrapy.Item):
    # 补声明字段的类名。名称要与后面item中的键一致。
    name = scrapy.Field()
    author = scrapy.Field()
    content = scrapy.Field()
    url = scrapy.Field()
