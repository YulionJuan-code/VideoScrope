import { useState, useRef, useEffect } from 'react';
import { Card, Row, Col, Checkbox, Button, Space, Tag, Table, Spin } from 'antd';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { Download, ZoomIn, ZoomOut } from 'lucide-react';
import ReactECharts from 'echarts-for-react';
import { getResults, getVideos, getLibraries, getVideoStreamUrl } from '../api';
import type { CharacterStatistics, AnalysisResult, Video as VideoType, CharacterLibrary } from '../types';

export function Results() {
  const { t } = useTranslation();
  const { taskId } = useParams();

  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [video, setVideo] = useState<VideoType | null>(null);
  const [library, setLibrary] = useState<CharacterLibrary | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedCharacters, setSelectedCharacters] = useState<string[]>([]);
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!taskId) return;
    setLoading(true);
    Promise.all([
      getResults(taskId),
      getVideos(),
      getLibraries(),
    ]).then(([r, videos, libs]) => {
      setResult(r);
      setVideo(videos.find(v => v.id === r.videoId) || null);
      setLibrary(libs.find(l => l.id === r.libraryId) || null);
      setSelectedCharacters(r.statistics.map(s => s.characterId));
    }).catch(err => {
      console.error('Failed to load results:', err);
    }).finally(() => setLoading(false));
  }, [taskId]);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid) return;
    const handleTimeUpdate = () => setCurrentTime(vid.currentTime);
    const handlePlay = () => setIsPlaying(true);
    const handlePause = () => setIsPlaying(false);
    vid.addEventListener('timeupdate', handleTimeUpdate);
    vid.addEventListener('play', handlePlay);
    vid.addEventListener('pause', handlePause);
    return () => {
      vid.removeEventListener('timeupdate', handleTimeUpdate);
      vid.removeEventListener('play', handlePlay);
      vid.removeEventListener('pause', handlePause);
    };
  }, [result]);

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />;
  if (!result || !video || !library) return <Card>Results not found</Card>;

  const filteredStatistics = result.statistics.filter(s =>
    selectedCharacters.includes(s.characterId)
  );
  const filteredSegments = result.segments.filter(s =>
    selectedCharacters.includes(s.characterId)
  );

  const videoStreamUrl = getVideoStreamUrl(video.id);

  // Pie chart
  const pieOption = {
    tooltip: { trigger: 'item', formatter: '{b}: {c}s ({d}%)' },
    legend: { orient: 'vertical', right: 10, top: 'center' },
    series: [{
      name: t('appearanceDuration'),
      type: 'pie',
      radius: ['40%', '70%'],
      avoidLabelOverlap: false,
      itemStyle: { borderRadius: 10, borderColor: '#fff', borderWidth: 2 },
      label: { show: true, formatter: '{b}: {d}%' },
      data: filteredStatistics.map(s => ({
        value: s.totalDuration,
        name: s.characterName,
        itemStyle: { color: s.color }
      }))
    }]
  };

  // Bar chart
  const barOption = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'value', name: t('seconds') },
    yAxis: { type: 'category', data: filteredStatistics.map(s => s.characterName) },
    series: [{
      name: t('appearanceDuration'),
      type: 'bar',
      data: filteredStatistics.map(s => ({
        value: s.totalDuration,
        itemStyle: { color: s.color }
      })),
      label: { show: true, position: 'right', formatter: '{c}s' }
    }]
  };

  const statisticsColumns = [
    {
      title: '角色',
      dataIndex: 'characterName',
      key: 'name',
      render: (name: string, record: CharacterStatistics) => (
        <Space>
          <div style={{ width: 16, height: 16, borderRadius: '50%', backgroundColor: record.color }} />
          <span>{name}</span>
        </Space>
      ),
    },
    { title: '出场时长', dataIndex: 'totalDuration', key: 'duration', render: (d: number) => `${d.toFixed(1)}s` },
    { title: '出场次数', dataIndex: 'appearanceCount', key: 'count' },
    { title: '占比', dataIndex: 'ratio', key: 'ratio', render: (r: number) => `${r.toFixed(1)}%` },
  ];

  const handleCharacterToggle = (characterId: string) => {
    setSelectedCharacters(prev =>
      prev.includes(characterId) ? prev.filter(id => id !== characterId) : [...prev, characterId]
    );
  };
  const handleSelectAll = () => setSelectedCharacters(result.statistics.map(s => s.characterId));
  const handleDeselectAll = () => setSelectedCharacters([]);
  const handleSegmentClick = (startTime: number) => {
    if (videoRef.current) videoRef.current.currentTime = startTime;
  };
  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  return (
    <div>
      {/* Header */}
      <Card style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Space size="large">
            <span><strong>视频:</strong> {video.fileName}</span>
            <span><strong>时长:</strong> {formatTime(video.duration)}</span>
            <span><strong>角色数:</strong> {library.characters.length}</span>
          </Space>
          <Button icon={<Download size={16} />}>{t('exportResults')}</Button>
        </div>
      </Card>

      {/* Video + Pie */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col xs={24} lg={12}>
          <Card title={t('videoPlayer')}>
            <div style={{ width: '100%', aspectRatio: '16/9', backgroundColor: '#000', borderRadius: 8, overflow: 'hidden' }}>
              <video ref={videoRef} style={{ width: '100%', height: '100%' }} controls src={videoStreamUrl} />
            </div>
            <div style={{ marginTop: 16, textAlign: 'center', color: '#666' }}>
              当前时间: {formatTime(currentTime)} / {formatTime(video.duration)}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title={t('statistics')}>
            <ReactECharts option={pieOption} style={{ height: 300 }} />
          </Card>
        </Col>
      </Row>

      {/* Filter */}
      <Card style={{ marginBottom: 16 }}>
        <div style={{ marginBottom: 16 }}>
          <Space>
            <strong>{t('filterCharacters')}:</strong>
            <Button size="small" onClick={handleSelectAll}>{t('selectAll')}</Button>
            <Button size="small" onClick={handleDeselectAll}>{t('deselectAll')}</Button>
          </Space>
        </div>
        <Space wrap>
          {result.statistics.map(stat => (
            <Checkbox
              key={stat.characterId}
              checked={selectedCharacters.includes(stat.characterId)}
              onChange={() => handleCharacterToggle(stat.characterId)}
            >
              <Space>
                <div style={{ width: 12, height: 12, borderRadius: '50%', backgroundColor: stat.color }} />
                <span>{stat.characterName}</span>
              </Space>
            </Checkbox>
          ))}
        </Space>
      </Card>

      {/* Timeline */}
      <Card title={t('timeline')} style={{ marginBottom: 16 }}>
        <div style={{ overflowX: 'auto' }}>
          <div style={{ minWidth: 1000, position: 'relative' }}>
            {/* Time scale */}
            <div style={{ display: 'flex', borderBottom: '2px solid #e8e8e8', marginBottom: 16, paddingBottom: 8, paddingLeft: 80 }}>
              {Array.from({ length: Math.ceil(video.duration / 30) + 1 }, (_, i) => (
                <div key={i} style={{ flex: 1, textAlign: i === 0 ? 'left' : 'center', fontSize: 12, color: '#666', fontWeight: 500 }}>
                  {formatTime(i * 30)}
                </div>
              ))}
            </div>

            {/* Character timelines */}
            {filteredStatistics.map(stat => {
              const charSegments = filteredSegments.filter(s => s.characterId === stat.characterId);
              return (
                <div key={stat.characterId} style={{ marginBottom: 16 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div style={{ width: 68, fontSize: 14, fontWeight: 500, display: 'flex', alignItems: 'center', gap: 6 }}>
                      <div style={{ width: 10, height: 10, borderRadius: '50%', backgroundColor: stat.color, flexShrink: 0 }} />
                      <span style={{ whiteSpace: 'nowrap' }}>{stat.characterName}</span>
                    </div>
                    <div style={{ flex: 1, height: 36, backgroundColor: '#f5f5f5', borderRadius: 6, position: 'relative', border: '1px solid #e8e8e8' }}>
                      {charSegments.map((segment, idx) => {
                        const left = (segment.startTime / video.duration) * 100;
                        const width = ((segment.endTime - segment.startTime) / video.duration) * 100;
                        return (
                          <div
                            key={idx}
                            onClick={() => handleSegmentClick(segment.startTime)}
                            style={{
                              position: 'absolute', left: `${left}%`, width: `${Math.max(width, 0.3)}%`,
                              height: '100%', backgroundColor: stat.color, borderRadius: 4,
                              cursor: 'pointer', opacity: 0.85, transition: 'all 0.2s',
                              boxShadow: '0 1px 2px rgba(0,0,0,0.1)'
                            }}
                            onMouseEnter={(e) => { e.currentTarget.style.opacity = '1'; e.currentTarget.style.transform = 'scaleY(1.1)'; }}
                            onMouseLeave={(e) => { e.currentTarget.style.opacity = '0.85'; e.currentTarget.style.transform = 'scaleY(1)'; }}
                            title={`${formatTime(segment.startTime)} - ${formatTime(segment.endTime)}`}
                          />
                        );
                      })}
                      {/* Playhead */}
                      <div style={{
                        position: 'absolute', left: `${(currentTime / video.duration) * 100}%`,
                        top: -4, bottom: -4, width: 2, backgroundColor: '#ff4d4f',
                        pointerEvents: 'none', zIndex: 10, boxShadow: '0 0 4px rgba(255,77,79,0.5)'
                      }} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </Card>

      {/* Stats Table + Bar */}
      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card title="角色统计表">
            <Table columns={statisticsColumns} dataSource={filteredStatistics} rowKey="characterId" pagination={false} size="small" />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="出场时长柱状图">
            <ReactECharts option={barOption} style={{ height: 400 }} />
          </Card>
        </Col>
      </Row>

      {/* Balance */}
      <Card title={t('balanceAnalysis')} style={{ marginTop: 16 }}>
        <Row gutter={16}>
          <Col span={6}><div style={{ textAlign: 'center' }}><div style={{ fontSize: 12, color: '#666', marginBottom: 8 }}>最高占比</div><div style={{ fontSize: 24, fontWeight: 600, color: '#1677FF' }}>{result.balance.maxRatio.toFixed(1)}%</div></div></Col>
          <Col span={6}><div style={{ textAlign: 'center' }}><div style={{ fontSize: 12, color: '#666', marginBottom: 8 }}>最低占比</div><div style={{ fontSize: 24, fontWeight: 600, color: '#52C41A' }}>{result.balance.minRatio.toFixed(1)}%</div></div></Col>
          <Col span={6}><div style={{ textAlign: 'center' }}><div style={{ fontSize: 12, color: '#666', marginBottom: 8 }}>标准差</div><div style={{ fontSize: 24, fontWeight: 600, color: '#FA8C16' }}>{result.balance.standardDeviation.toFixed(2)}</div></div></Col>
          <Col span={6}><div style={{ textAlign: 'center' }}><div style={{ fontSize: 12, color: '#666', marginBottom: 8 }}>均衡度</div><div style={{ fontSize: 24 }}><Tag color={result.balance.isBalanced ? 'green' : 'orange'}>{result.balance.isBalanced ? '均衡' : '不均衡'}</Tag></div></div></Col>
        </Row>
      </Card>
    </div>
  );
}
