-- =============================================================
-- BRFSS 美国成人肥胖率空间格局与群体差异分析
-- 数据库结构：事实表 + 维表 + 结果表 + 视图
--
-- 首次启动：docker compose up -d 时由 /docker-entrypoint-initdb.d 自动执行
-- 手动重跑：docker compose exec -T mysql \
--            mysql -uroot -p"$MYSQL_ROOT_PASSWORD" < sql/schema.sql
-- 注意：本脚本可重复执行（IF NOT EXISTS / INSERT IGNORE）
-- =============================================================

CREATE DATABASE IF NOT EXISTS brfss
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE brfss;

SET NAMES utf8mb4;

-- -------------------------------------------------------------
-- 维表
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_state (
  state_code    SMALLINT    NOT NULL COMMENT 'BRFSS _STATE（FIPS 编码）',
  state_abbr    CHAR(2)     NOT NULL COMMENT '两位缩写',
  state_name_cn VARCHAR(32) NOT NULL COMMENT '中文名',
  state_name_en VARCHAR(64) NOT NULL COMMENT '英文名',
  region        VARCHAR(16) NOT NULL COMMENT 'Northeast/Midwest/South/West/Territory',
  is_territory  TINYINT     NOT NULL DEFAULT 0 COMMENT '1=属地',
  PRIMARY KEY (state_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='州/属地维表';

CREATE TABLE IF NOT EXISTS dim_income (
  income_level TINYINT     NOT NULL COMMENT '_INCOMG1，1=最低，7=最高',
  label_cn     VARCHAR(32) NOT NULL,
  label_en     VARCHAR(64) NOT NULL,
  sort_order   TINYINT     NOT NULL,
  PRIMARY KEY (income_level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='收入档维表（金额区间以 2025 代码本为准）';

CREATE TABLE IF NOT EXISTS dim_edu (
  edu_level  TINYINT     NOT NULL COMMENT '_EDUCAG，1-4',
  label_cn   VARCHAR(32) NOT NULL,
  label_en   VARCHAR(64) NOT NULL,
  sort_order TINYINT     NOT NULL,
  PRIMARY KEY (edu_level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='教育档维表';

CREATE TABLE IF NOT EXISTS dim_race (
  race_code  TINYINT     NOT NULL COMMENT '_IMPRACE，1-6',
  label_cn   VARCHAR(32) NOT NULL,
  label_en   VARCHAR(64) NOT NULL,
  PRIMARY KEY (race_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='种族维表（编码以 2025 代码本核对为准）';

CREATE TABLE IF NOT EXISTS dim_age (
  age_group  TINYINT     NOT NULL COMMENT '_AGEG5YR，1-14',
  label_cn   VARCHAR(16) NOT NULL,
  label_en   VARCHAR(16) NOT NULL,
  sort_order TINYINT     NOT NULL,
  PRIMARY KEY (age_group)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='年龄五岁组维表（9 是有效组，不是缺失）';

-- -------------------------------------------------------------
-- 事实表
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_obesity (
  id              BIGINT       NOT NULL AUTO_INCREMENT,
  state_code      SMALLINT     NOT NULL COMMENT '_STATE',
  urban_rural     TINYINT      NULL COMMENT '_URBSTAT，1=城市，2=农村',
  income_level    TINYINT      NULL COMMENT '_INCOMG1，9=拒答已置空',
  edu_level       TINYINT      NULL COMMENT '_EDUCAG',
  age_group       TINYINT      NULL COMMENT '_AGEG5YR（1-14）',
  age_group6      TINYINT      NULL COMMENT '_AGE_G（1-6）',
  sex             TINYINT      NULL COMMENT 'SEXVAR，1=男，2=女',
  race_code       TINYINT      NULL COMMENT '_IMPRACE',
  weight          DOUBLE       NOT NULL COMMENT '_LLCPWT，分析主权重',
  stratum         INT          NULL COMMENT '_STSTR，分层',
  psu             BIGINT       NULL COMMENT '_PSU，初级抽样单元',
  bmi             DECIMAL(6,2) NULL COMMENT '_BMI5 / 100',
  bmi_cat         TINYINT      NULL COMMENT '_BMI5CAT，4=肥胖',
  obese           TINYINT GENERATED ALWAYS AS (
                    CASE WHEN bmi_cat = 4 THEN 1
                         WHEN bmi_cat IS NULL THEN NULL
                         ELSE 0 END
                  ) STORED COMMENT '派生：是否肥胖',
  no_exercise     TINYINT      NULL COMMENT '_TOTINDA，2=无运动',
  current_smoker  TINYINT      NULL COMMENT '_RFSMOK3，2=现吸烟',
  binge_drink     TINYINT      NULL COMMENT '_RFBING6，2=暴饮',
  fruit_low       TINYINT      NULL COMMENT '_FRTLT1A，2=水果不达标',
  veg_low         TINYINT      NULL COMMENT '_VEGLT1A，2=蔬菜不达标',
  sleep_hours     TINYINT      NULL COMMENT 'SLEPTIM1，仅 77/99 为缺失',
  gen_health      TINYINT      NULL COMMENT 'GENHLTH，1=极好 … 5=差',
  diabetes        TINYINT      NULL COMMENT 'DIABETE4，1=有，4=妊娠糖尿病',
  mihd            TINYINT      NULL COMMENT '_MICHD，1=有心梗/冠心病',
  PRIMARY KEY (id),
  KEY idx_state (state_code),
  KEY idx_income (income_level),
  KEY idx_state_income (state_code, income_level),
  KEY idx_bmi_cat (bmi_cat)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='肥胖分析事实表（1 行 = 1 位受访者）';

-- -------------------------------------------------------------
-- 结果表
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS result_state_rate (
  state_code SMALLINT     NOT NULL,
  n          INT          NOT NULL,
  rate       DECIMAL(6,4) NULL COMMENT '加权肥胖率',
  ci_lo      DECIMAL(6,4) NULL,
  ci_hi      DECIMAL(6,4) NULL,
  PRIMARY KEY (state_code),
  CONSTRAINT fk_rate_state FOREIGN KEY (state_code) REFERENCES dim_state (state_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='州级加权肥胖率与置信区间';

CREATE TABLE IF NOT EXISTS result_gradient (
  id        INT          NOT NULL AUTO_INCREMENT,
  dimension VARCHAR(16)  NOT NULL COMMENT 'income/edu/race/age/urban',
  level     SMALLINT     NOT NULL,
  n         INT          NOT NULL,
  rate      DECIMAL(6,4) NULL,
  ci_lo     DECIMAL(6,4) NULL,
  ci_hi     DECIMAL(6,4) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_dim_level (dimension, level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='阶层/群体梯度结果';

-- -------------------------------------------------------------
-- 演示视图（答辩时可直接查询）
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_obesity_by_state AS
SELECT s.state_code,
       s.state_abbr,
       s.state_name_cn,
       s.region,
       COUNT(*) AS n,
       ROUND(SUM(f.weight * f.obese) /
             NULLIF(SUM(CASE WHEN f.obese IS NOT NULL THEN f.weight END), 0), 4) AS weighted_rate
FROM fact_obesity f
JOIN dim_state s ON s.state_code = f.state_code
GROUP BY s.state_code, s.state_abbr, s.state_name_cn, s.region;

CREATE OR REPLACE VIEW v_obesity_by_income AS
SELECT i.income_level,
       i.label_cn,
       COUNT(*) AS n,
       ROUND(SUM(f.weight * f.obese) /
             NULLIF(SUM(CASE WHEN f.obese IS NOT NULL THEN f.weight END), 0), 4) AS weighted_rate
FROM fact_obesity f
JOIN dim_income i ON i.income_level = f.income_level
GROUP BY i.income_level, i.label_cn;
