本仓库包含：  
数据爬取脚本：Data Collection.py  
爬取结果示例：Comment sample.csv  
完整爬取结果：Comment_uncleaned.xlsx  
数据清洗脚本：Data Clean.py  
完整清洗后数据：Comment_cleaned.xlsx  
dify打标签工作流：AI Comment Classifier.yml  
打完标签后的数据：Comment_tagged.xlsx  
实验视频（部分加速）：Demo video.mp4  
  
【说明】：  
1、在爬取->清洗->打标签中间，会通过excel做一些数据格式的调整；  
2、Data collection.py中，在打印【找到 xxx 条一级评论线程】到【开始爬取第一条评论】之间会有一段等待时间。（单次测试建议滚动次数为0~1）  
