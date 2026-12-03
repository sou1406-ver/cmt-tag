"""Bounded visible-DOM collection. No private API or access-control bypass."""
import re
import time
from pathlib import Path
from uuid import uuid4

from .parser import observations

EXTRACT = Path(__file__).with_name('dom.js').read_text(encoding='utf-8')
BLOCKED = re.compile(r'captcha|checkpoint|temporarily blocked|tạm thời bị chặn|'
                     r'content isn.t available|nội dung này hiện không', re.I)


def dom(page,source,action='read'):
    """Chạy bộ đọc DOM JavaScript trên trang hiện tại để đọc nội dung hoặc yêu cầu mở thêm
    bình luận.
    """
    return page.execute_script('return ('+EXTRACT+')(arguments[0],arguments[1]);',source,action)


def access_barrier(page):
    """Kiểm tra URL và cảnh báo đang hiển thị để phát hiện trang đăng nhập, xác thực hoặc
    chặn truy cập.
    """
    if any(part in page.current_url for part in ('/login','/checkpoint','/captcha','/two_step_verification')):
        return True
    # Facebook can replace a heading between find_elements() and .text.
    # Read strings in one DOM snapshot, retaining visible access warnings.
    texts = page.execute_script('''return [...document.querySelectorAll('h1,h2,[role="alert"]')]
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility === 'visible')
        .map(el => el.innerText || '');''')
    return any(BLOCKED.search(text) for text in texts)


def collect(page, store, post):
    """Thu bình luận hiển thị của một bài bằng vòng mở thêm, đọc DOM và cuộn. Trả trạng thái,
    lý do dừng và các bước đã đi qua.
    """
    from selenium.webdriver.support.ui import WebDriverWait
    cfg = store.config
    deadline = time.monotonic() + cfg['post_timeout']
    session = uuid4().hex
    start_count = store.post_counts[post['post_url']]
    cap=post.get('max_comments',cfg['max_comments'])
    if cap is not None and start_count >= cap:
        return 'partial', 'comment_limit', []
    trace, pending, idle = ['NAVIGATE'], {}, 0
    parse_errors_seen=False
    page.set_page_load_timeout(cfg['wait_ms']/1000)
    page.get(post['post_url'])
    trace.append('WAIT')
    if access_barrier(page):
        return 'blocked', 'access_barrier', trace
    try:
        WebDriverWait(page,min(cfg['wait_ms']/1000,max(.001,deadline-time.monotonic())),poll_frequency=.1).until(
            lambda driver:dom(driver,post['post_url'],'inspect').get('status')=='ready')
    except Exception:
        if access_barrier(page): return 'blocked','access_barrier',trace
        probe=dom(page,post['post_url'],'inspect')
        store.append('errors.jsonl',{'code':'scope_diagnostic','post_url':post['post_url'],
                     'scope_status':probe.get('status'),'diagnostics':probe.get('diagnostics',{})})
        return 'partial', 'post_scope_not_found', trace
    reason, status = 'round_limit', 'partial'
    load_rounds,sort_rounds=0,0
    while load_rounds < cfg['max_rounds'] and sort_rounds < 20:
        if time.monotonic() >= deadline:
            reason = 'time_limit'
            break
        if access_barrier(page):
            status, reason = 'blocked', 'access_barrier'
            break
        scope=dom(page,post['post_url'],'inspect')
        if scope.get('displayed_count') is not None:
            store.displayed_counts[post['post_url']]=scope['displayed_count']
        if scope.get('status')!='ready':
            reason=scope.get('status','missing_scope'); break
        trace.append('SORT')
        sorting=dom(page,post['post_url'],'sort')
        if sorting.get('status')=='failed':
            reason='comment_sort_failed'; break
        if sorting.get('status') in ('opening','selecting','waiting'):
            sort_rounds+=1
            if sorting.get('element') is not None:
                try: sorting['element'].click()
                except Exception: pass
            try:
                WebDriverWait(page,min(cfg['settle_ms']/1000,max(.001,deadline-time.monotonic())),poll_frequency=.2).until(
                    lambda driver:dom(driver,post['post_url'],'sort').get('status') not in (sorting['status'],'waiting'))
            except Exception: pass
            # Re-resolve and confirm on the next bounded round; a menu option
            # being visible is not proof the selected filter changed.
            continue
        trace.append('SORT_'+sorting.get('status','unavailable').upper())
        load_rounds+=1
        trace.append('EXPAND')
        clicked = 0
        # Never click arbitrary page links. Restrict to comment containers or
        # comment-list buttons, with exact localized action labels.
        buttons = dom(page,post['post_url'],'buttons')
        for button in buttons[:cfg['max_actions']]:
            if time.monotonic() >= deadline:
                break
            try:
                if button.is_displayed() and button.is_enabled():
                    button.click()
                    clicked += 1
            except Exception as exc:
                # Fixed action budget; failure is reported via partial settle.
                store.append('errors.jsonl',{'code':'expand_click_failed','post_url':post['post_url'],
                                           'error_type':type(exc).__name__})
        trace.append('EXTRACT')
        candidates = dom(page,post['post_url'])
        parsed, errors = observations(candidates, post['post_url'])
        if errors:
            parse_errors_seen=True
            store.append('errors.jsonl', {'code':'parse_error','count':errors,'post_url':post['post_url']})
        added = 0
        for row in parsed:
            count = store.post_counts[post['post_url']]
            if cap is not None and count >= cap:
                reason = 'comment_limit'
                break
            if row['extraction_status']=='truncated':
                pending[row['comment_id'] or row['dom_observation_id']] = row
            else:
                pending.pop(row['comment_id'] or row['dom_observation_id'],None)
                added += store.add(row,post,session)
        if cap is not None and store.post_counts[post['post_url']]>=cap:
            reason='comment_limit'
        if reason == 'comment_limit':
            break
        trace.append('SCROLL')
        # Scroll nested dialog/list viewport when Facebook uses one, then page.
        scrolled=dom(page,post['post_url'],'scroll').get('moved',False)
        trace.append('SETTLE')
        # Explicit poll for DOM changes, bounded even for silent/no-comment pages.
        before = len(candidates)
        settled_change=False
        try:
            settled_change=bool(WebDriverWait(page,min(cfg['settle_ms']/1000,max(.001,deadline-time.monotonic())),poll_frequency=.1).until(
                lambda driver:dom(driver,post['post_url'],'inspect').get('comment_containers',before)!=before)
            )
        except Exception:
            pass
        # Clicking the same unchanged reply button is not collection progress.
        # A subsequent round will observe asynchronously loaded rows before
        # deciding the bounded visible range has stopped changing.
        idle = idle+1 if not added and not scrolled and not settled_change else 0
        if idle >= cfg['idle_rounds']:
            status = 'success' if parsed and not pending and not parse_errors_seen else 'partial'
            reason = ('unparsed_comments' if parse_errors_seen else 'visible_dom_exhausted') if parsed else 'no_recognized_comments'
            break
    for row in pending.values():
        if cap is None or store.post_counts[post['post_url']] < cap:
            store.add(row,post,session)
    if pending and status=='success':
        status, reason = 'partial','truncated_comments'
    if sort_rounds >= 20 and reason=='round_limit': reason='comment_sort_failed'
    return status, reason, trace + ['FINISH']


def run_posts(store, page, collector=collect, posts=None, finalize=True, sleeper=time.sleep):
    """Chạy crawler theo danh sách bài, bỏ qua bài đã hoàn tất và ghi trạng thái từng lần thử
    vào bộ lưu trữ.
    """
    done = {p['post_url'] for p in store.posts if p['status']=='success'}
    try:
        for post in (store.config['posts'] if posts is None else posts)[:store.config['max_posts']]:
            if post['post_url'] in done:
                continue
            if store.posts and store.config.get('post_delay',0):sleeper(store.config['post_delay'])
            for attempt in range(store.config['retries']+1):
                if attempt and store.config.get('post_delay',0):sleeper(store.config['post_delay'])
                started=time.monotonic();before=store.post_counts[post['post_url']]
                try:
                    status, reason, trace = collector(page,store,post)
                    cap=post.get('max_comments',store.config['max_comments'])
                    if (store.config.get('campaign_v2') and reason=='comment_limit' and cap is not None
                            and store.post_counts[post['post_url']]>=cap):
                        status='success' # requested cap fulfilled; total coverage still unknown
                    store.finish_post(post,status,reason,state_trace=trace,attempt=attempt+1,
                        elapsed_seconds=time.monotonic()-started,new_records=store.post_counts[post['post_url']]-before,
                        total_records_for_post=store.post_counts[post['post_url']],coverage_verified=False)
                    break
                except KeyboardInterrupt:
                    store.finish_post(post,'partial','interrupted',attempt=attempt+1,
                        elapsed_seconds=time.monotonic()-started,
                        total_records_for_post=store.post_counts[post['post_url']],coverage_verified=False)
                    raise
                except Exception as exc:
                    # Exception strings can contain URL query secrets or page text.
                    timeout=isinstance(exc,TimeoutError) or type(exc).__name__=='TimeoutException'
                    store.append('errors.jsonl', {'code':'browser_error','error_type':type(exc).__name__,
                                 'post_url':post['post_url'],'attempt':attempt+1})
                    if attempt == store.config['retries']:
                        store.finish_post(post,'partial' if timeout else 'failed','navigation_timeout' if timeout else 'retry_exhausted',attempt=attempt+1,
                            elapsed_seconds=time.monotonic()-started,total_records_for_post=store.post_counts[post['post_url']],coverage_verified=False)
            if store.posts and store.posts[-1]['status']=='blocked':break
        return store.finish() if finalize else None
    except BaseException:
        store.checkpoint('interrupted')
        raise
