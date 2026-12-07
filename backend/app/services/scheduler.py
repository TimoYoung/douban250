import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import SessionLocal
from app.models import Setting

logger = logging.getLogger(__name__)


class CrawlScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self._top250_job_id = "crawl_top250"
        self._user_job_id = "crawl_user_watched"
        self._meta_job_id = "metadata_backfill"
        self._imdb_job_id = "crawl_imdb"

    def start(self):
        """Start the scheduler with configured cron expressions."""
        top250_cron = self._get_setting("cron_expression", "0 9 * * 1")  # Default: Monday 9am
        user_cron = self._get_setting("user_scrape_cron", "")
        meta_cron = self._get_setting("metadata_cron", "")  # Default: disabled (auto-trigger covers it)

        if top250_cron:
            self._schedule_top250(top250_cron)
        if user_cron:
            self._schedule_user(user_cron)
        if meta_cron:
            self._schedule_meta(meta_cron)

        imdb_cron = self._get_setting("imdb_cron", "0 4 * * *")  # Default: Daily 4am
        if imdb_cron:
            self._schedule_imdb(imdb_cron)

        self.scheduler.start()
        logger.info(f"Scheduler started. Top250: {top250_cron or 'disabled'}, User: {user_cron or 'disabled'}, Metadata: {meta_cron or 'disabled'}, IMDb: {imdb_cron or 'disabled'}")

    def shutdown(self, wait: bool = True):
        self.scheduler.shutdown(wait=wait)

    def reschedule(self, cron_expression: str):
        """Reschedule the top250 crawl job."""
        self._set_setting("cron_expression", cron_expression)
        try:
            self.scheduler.reschedule_job(self._top250_job_id, trigger=self._build_cron_trigger(cron_expression))
            logger.info(f"Top250 rescheduled to: {cron_expression}")
        except Exception:
            self._schedule_top250(cron_expression)

    def reschedule_user(self, cron_expression: str):
        """Reschedule the user watched scrape job."""
        self._set_setting("user_scrape_cron", cron_expression)
        try:
            self.scheduler.reschedule_job(self._user_job_id, trigger=self._build_cron_trigger(cron_expression))
            logger.info(f"User scrape rescheduled to: {cron_expression}")
        except Exception:
            self._schedule_user(cron_expression)

    def remove_user_job(self):
        """Remove the user scrape cron job."""
        self._set_setting("user_scrape_cron", "")
        try:
            self.scheduler.remove_job(self._user_job_id)
            logger.info("User scrape job removed")
        except Exception:
            pass

    def reschedule_meta(self, cron_expression: str):
        """Reschedule the metadata backfill job."""
        self._set_setting("metadata_cron", cron_expression)
        try:
            self.scheduler.reschedule_job(self._meta_job_id, trigger=self._build_cron_trigger(cron_expression))
            logger.info(f"Metadata backfill rescheduled to: {cron_expression}")
        except Exception:
            self._schedule_meta(cron_expression)

    def remove_meta_job(self):
        """Remove the metadata backfill cron job."""
        self._set_setting("metadata_cron", "")
        try:
            self.scheduler.remove_job(self._meta_job_id)
            logger.info("Metadata backfill job removed")
        except Exception:
            pass

    def remove_top250_job(self):
        """Remove the top250 crawl cron job."""
        self._set_setting("cron_expression", "")
        try:
            self.scheduler.remove_job(self._top250_job_id)
            logger.info("Top250 crawl job removed")
        except Exception:
            pass

    def reschedule_imdb(self, cron_expression: str):
        """Reschedule the IMDb crawl job."""
        self._set_setting("imdb_cron", cron_expression)
        try:
            self.scheduler.reschedule_job(self._imdb_job_id, trigger=self._build_cron_trigger(cron_expression))
            logger.info(f"IMDb crawl rescheduled to: {cron_expression}")
        except Exception:
            self._schedule_imdb(cron_expression)

    def remove_imdb_job(self):
        """Remove the IMDb crawl cron job."""
        self._set_setting("imdb_cron", "")
        try:
            self.scheduler.remove_job(self._imdb_job_id)
            logger.info("IMDb crawl job removed")
        except Exception:
            pass

    def _get_setting(self, key: str, default: str = "") -> str:
        db = SessionLocal()
        try:
            setting = db.query(Setting).filter(Setting.key == key).first()
            if setting is None or setting.value is None:
                return default
            return setting.value
        finally:
            db.close()

    def _set_setting(self, key: str, value: str):
        db = SessionLocal()
        try:
            setting = db.query(Setting).filter(Setting.key == key).first()
            if not setting:
                setting = Setting(key=key, value=value)
                db.add(setting)
            else:
                setting.value = value
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _convert_cron_dow(dow: str) -> str:
        """将标准 cron 的 day_of_week 转换为 APScheduler 格式。

        标准 cron: 0=Sun, 1=Mon, 2=Tue, ..., 6=Sat
        APScheduler: 0=Mon, 1=Tue, 2=Wed, ..., 6=Sun
        """
        if dow == "*" or not dow:
            return dow
        # 处理数字
        if dow.isdigit():
            return str((int(dow) - 1) % 7)
        # 处理逗号分隔的多个值
        if "," in dow:
            return ",".join(CrawlScheduler._convert_cron_dow(v) for v in dow.split(","))
        # 处理范围 (如 1-5)
        if "-" in dow and dow.replace("-", "").isdigit():
            parts = dow.split("-")
            return f"{(int(parts[0]) - 1) % 7}-{(int(parts[1]) - 1) % 7}"
        # 命名值 (mon, tue, ...) 直接透传，APScheduler 也识别
        return dow

    @staticmethod
    def _build_cron_trigger(cron_expression: str) -> CronTrigger:
        """从标准 cron 表达式构建 CronTrigger，正确处理 day_of_week 映射。"""
        parts = cron_expression.strip().split()
        return CronTrigger(
            minute=parts[0] if len(parts) > 0 else "*",
            hour=parts[1] if len(parts) > 1 else "*",
            day=parts[2] if len(parts) > 2 else "*",
            month=parts[3] if len(parts) > 3 else "*",
            day_of_week=CrawlScheduler._convert_cron_dow(parts[4]) if len(parts) > 4 else "*",
        )

    def _schedule_top250(self, cron_expression: str):
        self.scheduler.add_job(
            _run_top250,
            trigger=self._build_cron_trigger(cron_expression),
            id=self._top250_job_id,
            replace_existing=True,
        )

    def _schedule_user(self, cron_expression: str):
        self.scheduler.add_job(
            _run_user_scrape,
            trigger=self._build_cron_trigger(cron_expression),
            id=self._user_job_id,
            replace_existing=True,
        )

    def _schedule_meta(self, cron_expression: str):
        self.scheduler.add_job(
            _run_metadata,
            trigger=self._build_cron_trigger(cron_expression),
            id=self._meta_job_id,
            replace_existing=True,
        )

    def _schedule_imdb(self, cron_expression: str):
        self.scheduler.add_job(
            _run_imdb,
            trigger=self._build_cron_trigger(cron_expression),
            id=self._imdb_job_id,
            replace_existing=True,
        )


def _run_top250():
    from app.services.crawler import crawl_top250
    from app.services.crawler import crawl_progress
    from app.services.retry_manager import get_retry_manager

    # 新的定时任务覆盖等待中的重试，并清掉昨日耗尽的次数
    try:
        retry_mgr = get_retry_manager()
        if retry_mgr.has_pending_retry("top250"):
            logger.info("Cancelling pending retry for top250 due to scheduled task")
        retry_mgr.cancel_retry("top250")
    except Exception as e:
        logger.warning(f"Failed to cancel retry: {e}")

    if crawl_progress["active"]:
        logger.warning("Crawl already running, skipping scheduled top250 crawl")
        return

    logger.info("Starting scheduled top250 crawl...")
    try:
        result = crawl_top250()
        logger.info(f"Top 250 crawl completed: {result}")
    except Exception as e:
        logger.error(f"Top 250 crawl failed: {e}")
        try:
            get_retry_manager().schedule_retry("top250", str(e))
        except Exception as retry_err:
            logger.error(f"Failed to schedule retry: {retry_err}")


def _run_user_scrape():
    from app.services.user_scraper import scrape_user_watched
    from app.services.crawler import crawl_progress
    from app.models.user import User

    if crawl_progress["active"]:
        logger.warning("Crawl already running, skipping scheduled user scrape")
        return

    db = SessionLocal()
    try:
        users = db.query(User).filter(
            User.is_active == True,
            User.douban_user_id.isnot(None),
        ).all()

        if not users:
            logger.warning("No users with douban configuration, skipping user scrape")
            return

        for user in users:
            logger.info(f"Starting scheduled user scrape for {user.username} ({user.douban_user_id})...")
            try:
                result = scrape_user_watched(user.douban_user_id, full=False, cookie=user.douban_cookie or "")
                logger.info(f"User scrape completed for {user.username}: {result}")
            except Exception as e:
                logger.error(f"User scrape failed for {user.username}: {e}")
    finally:
        db.close()


def _run_metadata():
    from app.services.metadata import run_backfill, meta_progress
    from app.services.crawler import crawl_progress

    if meta_progress["active"] or crawl_progress["active"]:
        logger.warning("Crawl/backfill already running, skipping metadata backfill")
        return

    logger.info("Starting scheduled metadata backfill...")
    try:
        result = run_backfill()
        logger.info(f"Metadata backfill completed: {result}")
    except Exception as e:
        logger.error(f"Metadata backfill failed: {e}")


def _run_imdb():
    from app.services.imdb_crawler import crawl_imdb_top250, get_imdb_progress
    from app.services.crawler import crawl_progress
    from app.services.retry_manager import get_retry_manager

    # 新的定时任务覆盖等待中的重试，并清掉昨日耗尽的次数
    try:
        retry_mgr = get_retry_manager()
        if retry_mgr.has_pending_retry("imdb"):
            logger.info("Cancelling pending retry for imdb due to scheduled task")
        retry_mgr.cancel_retry("imdb")
    except Exception as e:
        logger.warning(f"Failed to cancel retry: {e}")

    progress = get_imdb_progress()
    if progress["status"] == "running" or crawl_progress["active"]:
        logger.warning("Crawl already running, skipping scheduled IMDb crawl")
        return

    logger.info("Starting scheduled IMDb Top 250 crawl...")
    try:
        result = crawl_imdb_top250(SessionLocal)
        logger.info(f"IMDb crawl completed: {result}")
        if isinstance(result, dict) and result.get("status") == "error":
            try:
                get_retry_manager().schedule_retry("imdb", result.get("message", "Unknown error"))
            except Exception as retry_err:
                logger.error(f"Failed to schedule retry: {retry_err}")
    except Exception as e:
        logger.error(f"IMDb crawl failed: {e}")
        try:
            get_retry_manager().schedule_retry("imdb", str(e))
        except Exception as retry_err:
            logger.error(f"Failed to schedule retry: {retry_err}")


scheduler = CrawlScheduler()
