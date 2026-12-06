-- 维表种子数据（可重复执行）
USE brfss;
SET NAMES utf8mb4;

-- 州/属地：50 州 + DC + 关岛 + 波多黎各
INSERT IGNORE INTO dim_state (state_code, state_abbr, state_name_cn, state_name_en, region, is_territory) VALUES
(1,'AL','阿拉巴马','Alabama','South',0),
(2,'AK','阿拉斯加','Alaska','West',0),
(4,'AZ','亚利桑那','Arizona','West',0),
(5,'AR','阿肯色','Arkansas','South',0),
(6,'CA','加利福尼亚','California','West',0),
(8,'CO','科罗拉多','Colorado','West',0),
(9,'CT','康涅狄格','Connecticut','Northeast',0),
(10,'DE','特拉华','Delaware','South',0),
(11,'DC','哥伦比亚特区','District of Columbia','South',0),
(12,'FL','佛罗里达','Florida','South',0),
(13,'GA','佐治亚','Georgia','South',0),
(15,'HI','夏威夷','Hawaii','West',0),
(16,'ID','爱达荷','Idaho','West',0),
(17,'IL','伊利诺伊','Illinois','Midwest',0),
(18,'IN','印第安纳','Indiana','Midwest',0),
(19,'IA','艾奥瓦','Iowa','Midwest',0),
(20,'KS','堪萨斯','Kansas','Midwest',0),
(21,'KY','肯塔基','Kentucky','South',0),
(22,'LA','路易斯安那','Louisiana','South',0),
(23,'ME','缅因','Maine','Northeast',0),
(24,'MD','马里兰','Maryland','South',0),
(25,'MA','马萨诸塞','Massachusetts','Northeast',0),
(26,'MI','密歇根','Michigan','Midwest',0),
(27,'MN','明尼苏达','Minnesota','Midwest',0),
(28,'MS','密西西比','Mississippi','South',0),
(29,'MO','密苏里','Missouri','Midwest',0),
(30,'MT','蒙大拿','Montana','West',0),
(31,'NE','内布拉斯加','Nebraska','Midwest',0),
(32,'NV','内华达','Nevada','West',0),
(33,'NH','新罕布什尔','New Hampshire','Northeast',0),
(34,'NJ','新泽西','New Jersey','Northeast',0),
(35,'NM','新墨西哥','New Mexico','West',0),
(36,'NY','纽约','New York','Northeast',0),
(37,'NC','北卡罗来纳','North Carolina','South',0),
(38,'ND','北达科他','North Dakota','Midwest',0),
(39,'OH','俄亥俄','Ohio','Midwest',0),
(40,'OK','俄克拉何马','Oklahoma','South',0),
(41,'OR','俄勒冈','Oregon','West',0),
(42,'PA','宾夕法尼亚','Pennsylvania','Northeast',0),
(44,'RI','罗得岛','Rhode Island','Northeast',0),
(45,'SC','南卡罗来纳','South Carolina','South',0),
(46,'SD','南达科他','South Dakota','Midwest',0),
(47,'TN','田纳西','Tennessee','South',0),
(48,'TX','得克萨斯','Texas','South',0),
(49,'UT','犹他','Utah','West',0),
(50,'VT','佛蒙特','Vermont','Northeast',0),
(51,'VA','弗吉尼亚','Virginia','South',0),
(53,'WA','华盛顿','Washington','West',0),
(54,'WV','西弗吉尼亚','West Virginia','South',0),
(55,'WI','威斯康星','Wisconsin','Midwest',0),
(56,'WY','怀俄明','Wyoming','West',0),
(66,'GU','关岛','Guam','Territory',1),
(72,'PR','波多黎各','Puerto Rico','Territory',1);

-- 收入档（_INCOMG1；金额区间以 2025 代码本为准）
INSERT IGNORE INTO dim_income (income_level, label_cn, label_en, sort_order) VALUES
(1,'第1档（最低）','Less than $15,000',1),
(2,'第2档','$15,000-$24,999',2),
(3,'第3档','$25,000-$34,999',3),
(4,'第4档','$35,000-$49,999',4),
(5,'第5档','$50,000-$99,999',5),
(6,'第6档','$100,000-$199,999',6),
(7,'第7档（最高）','$200,000 or more',7);

-- 教育档（_EDUCAG）
INSERT IGNORE INTO dim_edu (edu_level, label_cn, label_en, sort_order) VALUES
(1,'未高中毕业','Did not graduate high school',1),
(2,'高中毕业/GED','Graduated high school',2),
(3,'大学肄业/技校','Attended college or technical school',3),
(4,'大学毕业及以上','Graduated college or technical school',4);

-- 种族（_IMPRACE；编码含义请按 2025 代码本核对）
INSERT IGNORE INTO dim_race (race_code, label_cn, label_en) VALUES
(1,'白人（非西语）','White, non-Hispanic'),
(2,'黑人（非西语）','Black, non-Hispanic'),
(3,'亚裔（非西语）','Asian, non-Hispanic'),
(4,'美洲原住民（非西语）','American Indian/Alaska Native, non-Hispanic'),
(5,'西语裔','Hispanic'),
(6,'多种族（非西语）','Multiracial, non-Hispanic');

-- 年龄五岁组（_AGEG5YR；9 = 60-64 岁，是有效组）
INSERT IGNORE INTO dim_age (age_group, label_cn, label_en, sort_order) VALUES
(1,'18-24','18-24',1),
(2,'25-29','25-29',2),
(3,'30-34','30-34',3),
(4,'35-39','35-39',4),
(5,'40-44','40-44',5),
(6,'45-49','45-49',6),
(7,'50-54','50-54',7),
(8,'55-59','55-59',8),
(9,'60-64','60-64',9),
(10,'65-69','65-69',10),
(11,'70-74','70-74',11),
(12,'75-79','75-79',12),
(13,'80-84','80-84',13),
(14,'85+','85+',14);
